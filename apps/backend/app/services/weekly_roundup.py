"""Weekly job roundup — one branded carousel-style card + caption to channels.

Picks the jobs closing this week (falling back to newest active), renders the
multi-job roundup card, and posts it once per week to WhatsApp channel + FB/IG
via the shared publisher. Deduped so a 5-minute cron can't repost.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.channel_publisher import _wants_card_image, publish_text_to_channels
from app.services.social_cards import render_multi_job_card

logger = logging.getLogger(__name__)

_KIND = "weekly_roundup"


def _posted_this_week(supabase: Client) -> bool:
    try:
        since = (datetime.now(timezone.utc) - timedelta(days=6)).isoformat()
        res = (
            supabase.table("channel_publish_log")
            .select("id")
            .eq("publish_kind", _KIND)
            .eq("success", True)
            .gte("published_at", since)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        logger.warning("weekly roundup dedup check failed", exc_info=True)
        return False


def _pick_jobs(supabase: Client) -> list[dict[str, Any]]:
    today = datetime.now(timezone.utc).date()
    closing = (
        supabase.table("jobs")
        .select("id, title, company, closing_date")
        .eq("is_active", True)
        .eq("is_review_required", False)
        .gte("closing_date", today.isoformat())
        .lte("closing_date", (today + timedelta(days=7)).isoformat())
        .order("closing_date")
        .limit(5)
        .execute()
    )
    jobs = closing.data or []
    if jobs:
        return jobs
    newest = (
        supabase.table("jobs")
        .select("id, title, company, closing_date")
        .eq("is_active", True)
        .eq("is_review_required", False)
        .order("created_at", desc=True)
        .limit(5)
        .execute()
    )
    return newest.data or []


def _format_text(title: str, jobs: list[dict[str, Any]]) -> str:
    base = get_settings().app_url.rstrip("/")
    lines = [f"🗓️ *{title}*", ""]
    for i, job in enumerate(jobs, 1):
        closes = job.get("closing_date")
        tail = f" (closes {closes})" if closes else ""
        lines.append(f"{i}. {job.get('title')} — {job.get('company') or 'Employer'}{tail}")
    lines += ["", f"👉 See all: {base}/jobs", "", "_ZedApply — AI-matched jobs for Zambia_"]
    return "\n".join(lines)


async def run_weekly_roundup(supabase: Client) -> dict[str, int]:
    if _posted_this_week(supabase):
        return {"published": 0, "skipped": 1, "reason": "already_posted_this_week"}
    jobs = _pick_jobs(supabase)
    if not jobs:
        return {"published": 0, "skipped": 1, "reason": "no_jobs"}

    title = "Top jobs closing this week"
    image_url = None
    if _wants_card_image():
        try:
            card = await render_multi_job_card(title, jobs, supabase, slug="weekly-roundup")
            image_url = card.get("design_url")
        except Exception:
            logger.warning("weekly roundup card render failed", exc_info=True)

    text = _format_text(title, jobs)
    results = await publish_text_to_channels(
        supabase, text, publish_kind=_KIND, image_url=image_url
    )
    published = 1 if any(results.values()) else 0
    return {"published": published, "failed": 1 - published, "jobs": len(jobs)}
