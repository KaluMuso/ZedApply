"""Daily salary-spotlight channel post (publish_kind: salary_spotlight).

Posts ONE salary-led card per day: the newest active, non-review job with
both salary_min and salary_max set that closes at least 3 days out and has
not already had a spotlight. Renders the salary-hero card
(social_cards.render_salary_card_local) and publishes through the same
channel_publisher pipeline as new-job posts, so pacing, dedup
(channel_publish_log, migration 179 allows the kind) and per-channel
gating all apply unchanged.

Fired from the deadline-reminders cron endpoint
(POST /admin/growth/deadline-reminders) — every 5 minutes, but the
once-per-day guard means at most one post actually goes out.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.services.channel_publisher import (
    _already_published,
    _job_url,
    _wants_card_image,
    publish_text_to_channels,
)
from app.services.job_social_card import format_salary_range
from app.services.social_cards import render_salary_card_local

logger = logging.getLogger(__name__)

PUBLISH_KIND = "salary_spotlight"

# Don't spotlight jobs about to close — the post would advertise a role
# readers can barely apply to. 3+ days keeps the CTA honest.
MIN_DAYS_TO_CLOSE = 3

# Same floor channel_publisher uses: a near-empty description means the
# job page the post links to has nothing to show.
_MIN_DESCRIPTION_CHARS = 80

# How many newest salary-bearing jobs to consider before giving up
# (older ones have likely been spotlighted already or are stale).
_PICK_LIMIT = 10


def _spotlight_posted_today(supabase: Client) -> bool:
    """True if a salary spotlight already went out today (UTC).

    The cron fires every 5 minutes; this caps the spotlight at one per
    day across ALL jobs (the per-job dedup below only blocks repeats of
    the same job). Mirrors behavioral_content._published_behavioral_today.
    """
    try:
        start = (
            datetime.now(timezone.utc)
            .replace(hour=0, minute=0, second=0, microsecond=0)
            .isoformat()
        )
        res = (
            supabase.table("channel_publish_log")
            .select("id")
            .eq("publish_kind", PUBLISH_KIND)
            .eq("success", True)
            .gte("published_at", start)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        logger.warning("salary spotlight once-per-day check failed", exc_info=True)
        return False


def format_salary_spotlight_post(job: dict[str, Any]) -> str:
    """Salary-led copy: 💰 K X – K Y • title at company + apply link."""
    salary = format_salary_range(job)
    title = job.get("title") or "Opportunity"
    company = job.get("company") or "Employer"
    return "\n".join(
        [
            f"💰 *{salary}*",
            f"{title} at {company}",
            "",
            f"👉 Apply now: {_job_url(str(job.get('id') or ''))}",
        ]
    )


async def _render_spotlight_card(supabase: Client, job: dict[str, Any]) -> str | None:
    """Salary-hero card URL, or None (callers post text-only on failure)."""
    if not _wants_card_image():
        return None
    try:
        card = await render_salary_card_local(
            {
                "salary": format_salary_range(job),
                "title": str(job.get("title") or ""),
                "company": str(job.get("company") or ""),
                "location": str(job.get("location") or ""),
                "deadline": str(job.get("closing_date") or ""),
            },
            supabase,
            slug=f"salary-{job.get('id')}",
        )
        return card.get("design_url")
    except Exception:
        logger.warning(
            "salary spotlight card render failed job=%s", job.get("id"), exc_info=True
        )
        return None


def _pick_candidates(supabase: Client) -> list[dict[str, Any]]:
    """Newest active non-review jobs with full salary data, closing 3+ days out."""
    min_close = (date.today() + timedelta(days=MIN_DAYS_TO_CLOSE)).isoformat()
    res = (
        supabase.table("jobs")
        .select(
            "id, title, company, location, closing_date, "
            "salary_min, salary_max, description"
        )
        .eq("is_active", True)
        .eq("is_review_required", False)
        .not_.is_("salary_min", "null")
        .not_.is_("salary_max", "null")
        .gte("closing_date", min_close)
        .order("created_at", desc=True)
        .limit(_PICK_LIMIT)
        .execute()
    )
    return res.data or []


async def publish_salary_spotlight(supabase: Client) -> dict[str, Any]:
    """Post at most one salary spotlight; dedup per day and per job."""
    if _spotlight_posted_today(supabase):
        return {"sent": 0, "skipped": 1, "reason": "already_published_today"}

    for job in _pick_candidates(supabase):
        jid = str(job["id"])
        # Belt-and-braces: the query filters NULLs, but 0 (falsy) salary
        # values would render as an empty/one-sided range.
        if not (job.get("salary_min") and job.get("salary_max")):
            continue
        if len((job.get("description") or "").strip()) < _MIN_DESCRIPTION_CHARS:
            continue
        if await _already_published(supabase, jid, PUBLISH_KIND):
            continue

        image_url = await _render_spotlight_card(supabase, job)
        res = await publish_text_to_channels(
            supabase,
            format_salary_spotlight_post(job),
            job_id=jid,
            publish_kind=PUBLISH_KIND,
            image_url=image_url,
        )
        if any(res.values()):
            return {"sent": 1, "skipped": 0, "job_id": jid}
        # One attempt per run — pacing likely gated the channels, so
        # trying the next job would just burn the queue for nothing.
        return {"sent": 0, "skipped": 1, "job_id": jid, "reason": "publish_failed"}

    return {"sent": 0, "skipped": 0, "reason": "no_eligible_job"}
