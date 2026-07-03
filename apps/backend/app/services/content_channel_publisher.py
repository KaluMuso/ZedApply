"""Publish content_posts rows to WhatsApp Channel (+ optional Facebook)."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.channel_publisher import publish_text_to_channels
from app.services.content_post_metadata import merge_content_post_metadata

logger = logging.getLogger(__name__)

METRIC = "content_factory_channel"


def format_content_post_message(post: dict[str, Any]) -> str:
    title = (post.get("title") or post.get("kind") or "ZedApply tip").replace("_", " ").title()
    body = (post.get("body") or "").strip()
    lines = [f"*{title}*", "", body, "", "_ZedApply — AI-matched jobs for Zambia_"]
    return "\n".join(lines)


def _is_channel_published(metadata: dict[str, Any] | None) -> bool:
    if not metadata:
        return False
    return bool(metadata.get("channel_published_at"))


def _review_status(metadata: dict[str, Any] | None) -> str | None:
    value = (metadata or {}).get("review_status")
    return value if isinstance(value, str) else None


async def publish_content_post_to_channel(
    supabase: Client,
    post_id: str,
) -> dict[str, bool]:
    """Publish one content_posts row when not yet channel-published."""
    settings = get_settings()
    if not settings.whatsapp_channel_publish_enabled and not settings.facebook_group_webhook_url:
        return {}

    res = (
        supabase.table("content_posts")
        .select("id, kind, title, body, platform, metadata")
        .eq("id", post_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        return {}

    post = res.data[0]
    metadata = dict(post.get("metadata") or {})
    if post.get("platform") == "whatsapp_channel" or _is_channel_published(metadata):
        return {}
    # Admin review gate: a skipped post must never publish, even when a
    # caller (factory insert hook, cron, manual endpoint) targets it directly.
    if _review_status(metadata) == "skipped":
        return {}

    # Atomic claim (compare-and-swap on platform): two concurrent callers —
    # two admin tabs, or the repost cron racing a manual publish — can both
    # pass the guards above; only the one whose conditional UPDATE matches a
    # row may publish. platform is CHECK-constrained (migration 149), so we
    # claim straight to 'whatsapp_channel' and release on failure. A crash
    # inside the claim→publish window leaves the post marked published but
    # unsent — preferred over double-posting to the public channel.
    prior_platform = post.get("platform") or "internal"
    claim = (
        supabase.table("content_posts")
        .update({"platform": "whatsapp_channel"})
        .eq("id", post_id)
        .eq("platform", prior_platform)
        .execute()
    )
    if not claim.data:
        return {}

    text = format_content_post_message(post)
    try:
        results = await publish_text_to_channels(
            supabase,
            text,
            publish_kind="content_factory",
        )
        if any(results.values()):
            merge_content_post_metadata(
                supabase,
                post_id,
                {
                    "channel_published_at": datetime.now(timezone.utc).isoformat(),
                    "channel_publish_results": results,
                },
            )
            record_automation_success(supabase, METRIC)
        else:
            _release_claim(supabase, post_id, prior_platform)
        return results
    except Exception as exc:
        record_automation_failure(supabase, METRIC, str(exc))
        logger.warning("content channel publish failed post_id=%s", post_id, exc_info=True)
        _release_claim(supabase, post_id, prior_platform)
        return {}


def _release_claim(supabase: Client, post_id: str, prior_platform: str) -> None:
    """Return a claimed-but-unpublished post to its pre-claim platform."""
    try:
        supabase.table("content_posts").update({"platform": prior_platform}).eq(
            "id", post_id
        ).eq("platform", "whatsapp_channel").execute()
    except Exception:
        logger.warning(
            "failed to release channel-publish claim post_id=%s", post_id, exc_info=True
        )


async def repost_unpublished_content_to_channel(
    supabase: Client,
    *,
    limit: int = 20,
) -> dict[str, int]:
    """Batch-publish internal content_posts that have not been channel-published."""
    settings = get_settings()
    if not settings.whatsapp_channel_publish_enabled and not settings.facebook_group_webhook_url:
        return {"published": 0, "skipped": 0, "failed": 0}

    res = (
        supabase.table("content_posts")
        .select("id, metadata, platform")
        .eq("platform", "internal")
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    published = skipped = failed = 0
    for row in res.data or []:
        if row.get("platform") == "whatsapp_channel" or _is_channel_published(
            row.get("metadata") or {}
        ):
            skipped += 1
            continue
        # Batch/cron path honors the admin review gate: 'skipped' is rejected
        # and 'pending' is awaiting review. Posts with no review_status are
        # auto-approved factory formats and keep flowing (plan §2a/b).
        if _review_status(row.get("metadata")) in ("skipped", "pending"):
            skipped += 1
            continue
        results = await publish_content_post_to_channel(supabase, str(row["id"]))
        if any(results.values()):
            published += 1
        elif results == {}:
            skipped += 1
        else:
            failed += 1
    return {"published": published, "skipped": skipped, "failed": failed}
