"""Admin social postings — content queue, publish log, asset integrations.

Backs the admin portal "Social" page: review the AI content-factory queue
(public.content_posts), see what was published where, push a post to the
WhatsApp channel manually, and generate visual assets via the optional
Canva (job-card images) and Seedance (short videos) integrations.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.core.deps import get_supabase, require_admin
from app.services.canva_api import canva_enabled, canva_status, render_job_card
from app.services.content_channel_publisher import (
    publish_content_post_to_channel,
    repost_unpublished_content_to_channel,
)
from app.services.content_post_metadata import merge_content_post_metadata
from app.services.job_card_renderer import local_card_status, render_job_card_local
from app.services.social_graph_publisher import social_graph_status
from app.services.seedance_api import (
    create_video_task,
    get_video_task,
    seedance_enabled,
    seedance_status,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/social",
    tags=["Admin Social"],
    dependencies=[Depends(require_admin)],
)

_VIDEO_KINDS = {"reel_script", "tiktok_script"}
# ARK task statuses that will never produce a video (task lifecycle:
# queued → running → succeeded | failed | cancelled).
_TERMINAL_TASK_FAILURES = {"failed", "cancelled", "canceled", "expired"}


class ReviewUpdate(BaseModel):
    review_status: Literal["approved", "skipped", "pending"]


def _fetch_post(post_id: str, supabase) -> dict[str, Any]:
    res = (
        supabase.table("content_posts")
        .select("id, kind, platform, title, body, metadata, created_at")
        .eq("id", post_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Content post not found")
    return res.data[0]


@router.get("/content-posts")
async def list_content_posts(
    limit: int = Query(50, ge=1, le=200),
    kind: str | None = Query(None),
    platform: str | None = Query(None),
    supabase=Depends(get_supabase),
):
    query = (
        supabase.table("content_posts")
        .select("id, kind, platform, title, body, metadata, created_at")
        .order("created_at", desc=True)
        .limit(limit)
    )
    if kind:
        query = query.eq("kind", kind)
    if platform:
        query = query.eq("platform", platform)
    res = query.execute()
    return {"items": res.data or []}


@router.patch("/content-posts/{post_id}")
async def update_review_status(
    post_id: str,
    body: ReviewUpdate,
    supabase=Depends(get_supabase),
):
    _fetch_post(post_id, supabase)  # 404 guard
    # Merge-only write: overwriting the whole metadata column here raced the
    # asset endpoints and the publisher and silently dropped their keys.
    merge_content_post_metadata(
        supabase,
        post_id,
        {
            "review_status": body.review_status,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return {"id": post_id, "review_status": body.review_status}


@router.post("/content-posts/{post_id}/publish-channel")
async def publish_post_to_channel(
    post_id: str,
    supabase=Depends(get_supabase),
):
    result = await publish_content_post_to_channel(supabase, post_id)
    return {"id": post_id, "result": result}


@router.post("/repost-channel")
async def repost_channel(
    limit: int = Query(20, ge=1, le=100),
    supabase=Depends(get_supabase),
):
    """Batch-publish queued posts to the WhatsApp channel now.

    Same service the n8n content-factory cron drives (content_repost_channel);
    honors the review gate — skipped/pending posts are not published.
    """
    return await repost_unpublished_content_to_channel(supabase, limit=limit)


@router.get("/publish-log")
async def publish_log(
    limit: int = Query(50, ge=1, le=200),
    supabase=Depends(get_supabase),
):
    try:
        res = (
            supabase.table("channel_publish_log")
            .select("*")
            .order("published_at", desc=True)
            .limit(limit)
            .execute()
        )
        return {"items": res.data or []}
    except Exception:
        logger.warning("channel_publish_log read failed", exc_info=True)
        return {"items": []}


@router.get("/integrations")
async def integrations_status():
    return {
        "integrations": [
            canva_status(),
            seedance_status(),
            local_card_status(),
            social_graph_status(),
        ]
    }


@router.post("/content-posts/{post_id}/generate-asset")
async def generate_asset(
    post_id: str,
    supabase=Depends(get_supabase),
):
    """Generate a visual asset for a queued post.

    Video-script posts route to Seedance (async task, id stored on the
    post); everything else routes to Canva (branded card image).
    """
    post = _fetch_post(post_id, supabase)
    metadata = dict(post.get("metadata") or {})
    kind = str(post.get("kind") or "")

    if kind in _VIDEO_KINDS:
        if not seedance_enabled():
            raise HTTPException(
                status_code=503,
                detail="Seedance is not configured. Set SEEDANCE_API_KEY to "
                "generate videos from reel scripts.",
            )
        # Video generation is paid — refuse to spawn a parallel task while
        # one is pending or already finished. Retry is allowed after failure.
        if metadata.get("seedance_task_id") and metadata.get("asset_status") in (
            "video_generating",
            "video_ready",
        ):
            raise HTTPException(
                status_code=409,
                detail="A video task already exists for this post "
                f"({metadata['seedance_task_id']}); check its status instead.",
            )
        try:
            task = await create_video_task(str(post.get("body") or ""))
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        merge_content_post_metadata(
            supabase,
            post_id,
            {"seedance_task_id": task["task_id"], "asset_status": "video_generating"},
        )
        return {"id": post_id, "asset": task}

    # Non-video kinds -> branded card image. Prefer Canva when fully configured
    # (Enterprise autofill); otherwise render locally with Pillow for free.
    card_fields = {
        "title": str(post.get("title") or ""),
        "company": str(metadata.get("company") or ""),
        "salary": str(metadata.get("salary") or ""),
        "location": str(metadata.get("location") or ""),
        "deadline": str(metadata.get("deadline") or ""),
        "category": str(metadata.get("category") or kind or ""),
        "body": str(post.get("body") or "")[:280],
    }
    card: dict[str, Any] | None = None
    if canva_enabled():
        try:
            card = await render_job_card(card_fields)
        except ValueError as exc:
            logger.warning("Canva render failed, falling back to local: %s", exc)
    if card is None:
        try:
            card = await render_job_card_local(card_fields, supabase, slug=post_id)
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    merge_content_post_metadata(
        supabase,
        post_id,
        {
            "asset_provider": card.get("provider", "canva"),
            "asset_image_url": card.get("design_url"),
            "asset_design_id": card.get("design_id"),
            "asset_status": card.get("status"),
            # Legacy key kept in sync for older readers of the metadata.
            "canva_design_url": card.get("design_url"),
        },
    )
    return {"id": post_id, "asset": card}


@router.get("/content-posts/{post_id}/asset-status")
async def asset_status(
    post_id: str,
    supabase=Depends(get_supabase),
):
    post = _fetch_post(post_id, supabase)
    metadata = dict(post.get("metadata") or {})
    task_id = metadata.get("seedance_task_id")
    if task_id and seedance_enabled():
        try:
            task = await get_video_task(str(task_id))
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if task.get("video_url"):
            merge_content_post_metadata(
                supabase,
                post_id,
                {"asset_status": "video_ready", "seedance_video_url": task["video_url"]},
            )
        elif str(task.get("status") or "").lower() in _TERMINAL_TASK_FAILURES:
            # Persist terminal failure — otherwise asset_status stays
            # 'video_generating' forever and the generate-asset duplicate
            # guard (409) permanently blocks regenerating this post.
            merge_content_post_metadata(
                supabase,
                post_id,
                {
                    "asset_status": "video_failed",
                    "seedance_task_error": str(task.get("status")),
                },
            )
        return {"id": post_id, "asset": task}
    return {
        "id": post_id,
        "asset": {
            "status": metadata.get("asset_status") or "none",
            "provider": metadata.get("asset_provider"),
            "design_url": metadata.get("asset_image_url")
            or metadata.get("canva_design_url"),
            "video_url": metadata.get("seedance_video_url"),
        },
    }
