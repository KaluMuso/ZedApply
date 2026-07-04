"""Behavioral content engine v2 — DB aggregations + auto channel publish."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.channel_publisher import publish_text_to_channels

logger = logging.getLogger(__name__)

METRIC = "behavioral_content"


def _iso_days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _published_behavioral_today(supabase: Client) -> bool:
    """True if a behavioral post already went out today.

    The auto-publish cron fires every 5 minutes; behavioral market-insight
    posts should go out once per day, so this gates re-publishing.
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
            .eq("publish_kind", "behavioral")
            .eq("success", True)
            .gte("published_at", start)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        logger.warning("behavioral once-per-day check failed", exc_info=True)
        return False


async def _applicant_counts_by_job(
    supabase: Client, *, since: str, limit: int = 20
) -> list[dict[str, Any]]:
    """Proxy for 'applicants' via saved_jobs rows per job."""
    try:
        rows = (
            supabase.table("saved_jobs")
            .select("job_id")
            .gte("created_at", since)
            .execute()
        )
        counts: dict[str, int] = {}
        for row in rows.data or []:
            jid = str(row.get("job_id") or "")
            if jid:
                counts[jid] = counts.get(jid, 0) + 1
        top = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:limit]
        if not top:
            return []
        job_ids = [t[0] for t in top]
        jobs = (
            supabase.table("jobs")
            .select("id, title, company, location")
            .in_("id", job_ids)
            .execute()
        )
        by_id = {str(j["id"]): j for j in (jobs.data or [])}
        return [
            {**by_id[jid], "applicant_count": cnt}
            for jid, cnt in top
            if jid in by_id
        ]
    except Exception:
        logger.warning("applicant_counts_by_job failed", exc_info=True)
        return []


async def build_behavioral_payload(supabase: Client) -> dict[str, Any]:
    """Full behavioral stats + formatted channel posts."""
    week_ago = _iso_days_ago(7)
    day_ago = _iso_days_ago(1)
    settings = get_settings()
    base = settings.app_url.rstrip("/")

    payload: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "site_url": base,
        "posts": [],
        "social_hooks": [],
    }

    apps_week = (
        supabase.table("saved_jobs")
        .select("id", count="exact")
        .gte("created_at", week_ago)
        .execute()
    )
    apps_count = apps_week.count or 0
    payload["applications_this_week"] = apps_count
    if apps_count > 0:
        hook = f"📊 {apps_count} people tracked job applications on ZedApply this week."
        payload["social_hooks"].append(hook)
        payload["posts"].append(hook)

    top_applied = await _applicant_counts_by_job(supabase, since=week_ago, limit=10)
    payload["top_applied_jobs"] = top_applied
    if top_applied:
        lines = ["🔥 *Top jobs this week on ZedApply:*"]
        for i, j in enumerate(top_applied[:5], 1):
            lines.append(
                f"{i}. {j.get('title')} ({j.get('applicant_count')} saves) — {base}/jobs/{j['id']}"
            )
        post = "\n".join(lines) + f"\n\n👉 Browse all: {base}/jobs"
        payload["posts"].append(post)
        payload["social_hooks"].append(
            f"Top role: {top_applied[0].get('title')} — {top_applied[0].get('applicant_count')} applicants this week."
        )

    low_comp = [j for j in top_applied if j.get("applicant_count", 99) < 20]
    payload["low_competition_jobs"] = low_comp[:5]
    if low_comp:
        j = low_comp[0]
        hook = (
            f"💡 Fewer than 20 applicants so far: {j.get('title')} at {j.get('company')}. "
            f"Apply: {base}/jobs/{j['id']}"
        )
        payload["social_hooks"].append(hook)
        payload["posts"].append(hook)

    latest = (
        supabase.table("jobs")
        .select("id, title, company, created_at")
        .eq("is_active", True)
        .order("created_at", desc=True)
        .limit(10)
        .execute()
    )
    payload["latest_jobs"] = latest.data or []
    new_today = (
        supabase.table("jobs")
        .select("id", count="exact")
        .eq("is_active", True)
        .gte("created_at", day_ago)
        .execute()
    )
    new_count = new_today.count or 0
    payload["new_jobs_today"] = new_count
    if new_count:
        payload["social_hooks"].append(f"🆕 {new_count} new jobs posted today on ZedApply.")
        payload["posts"].append(
            f"🆕 *{new_count} new opportunities* posted today.\n👉 {base}/jobs"
        )

    closing = (
        supabase.table("jobs")
        .select("id, title, company, closing_date")
        .eq("is_active", True)
        .gte("closing_date", datetime.now(timezone.utc).date().isoformat())
        .lte(
            "closing_date",
            (datetime.now(timezone.utc) + timedelta(days=7)).date().isoformat(),
        )
        .order("closing_date")
        .limit(10)
        .execute()
    )
    payload["closing_this_week"] = closing.data or []
    if closing.data:
        payload["social_hooks"].append(
            f"⏰ {len(closing.data)} roles close this week — don't miss out."
        )

    high_pay = (
        supabase.table("jobs")
        .select("id, title, company, salary_max")
        .eq("is_active", True)
        .not_.is_("salary_max", "null")
        .order("salary_max", desc=True)
        .limit(5)
        .execute()
    )
    payload["highest_paying_jobs"] = high_pay.data or []

    grad = (
        supabase.table("jobs")
        .select("id, title, company")
        .eq("is_active", True)
        .eq("employment_type", "internship")
        .gte("created_at", day_ago)
        .limit(5)
        .execute()
    )
    payload["graduate_jobs_today"] = grad.data or []

    return payload


async def run_behavioral_content_engine(supabase: Client) -> dict[str, int]:
    """Generate behavioral posts and auto-publish to WA Channel + FB."""
    settings = get_settings()
    data = await build_behavioral_payload(supabase)
    published = failed = 0

    posts: list[str] = data.get("posts") or []
    if not posts and data.get("social_hooks"):
        posts = list(data["social_hooks"])

    # Once-per-day gate — the auto-publish cron runs every 5 minutes.
    if settings.behavioral_content_auto_publish and _published_behavioral_today(
        supabase
    ):
        return {
            "published": 0,
            "failed": 0,
            "skipped": len(posts),
            "hooks": len(data.get("social_hooks") or []),
            "reason": "already_published_today",
        }

    for text in posts[:5]:
        if not text.strip():
            continue
        if settings.behavioral_content_auto_publish:
            try:
                res = await publish_text_to_channels(
                    supabase,
                    text,
                    job_id=None,
                    publish_kind="behavioral",
                )
                if any(res.values()):
                    published += 1
                else:
                    failed += 1
            except Exception as exc:
                failed += 1
                record_automation_failure(supabase, METRIC, str(exc))
        else:
            failed += 1

    if published:
        record_automation_success(supabase, METRIC, count=published)
    return {"published": published, "failed": failed, "hooks": len(data.get("social_hooks") or [])}
