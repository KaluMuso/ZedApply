"""Behavioral growth stats for n8n content automation and social posts."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)


def _iso_days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


async def fetch_growth_insights(supabase: Client) -> dict[str, Any]:
    """Aggregate shareable labor-market stats from live DB rows."""
    week_ago = _iso_days_ago(7)
    day_ago = _iso_days_ago(1)
    month_ago = _iso_days_ago(30)

    insights: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "site_url": "https://www.zedapply.com",
    }

    try:
        apps_week = (
            supabase.table("saved_jobs")
            .select("id", count="exact")
            .gte("created_at", week_ago)
            .execute()
        )
        insights["applications_this_week"] = apps_week.count or 0
    except Exception:
        logger.warning("growth_insights applications count failed", exc_info=True)
        insights["applications_this_week"] = 0

    try:
        jobs_today = (
            supabase.table("jobs")
            .select("id", count="exact")
            .eq("is_active", True)
            .gte("created_at", day_ago)
            .execute()
        )
        insights["new_jobs_today"] = jobs_today.count or 0
    except Exception:
        insights["new_jobs_today"] = 0

    try:
        grad_jobs = (
            supabase.table("jobs")
            .select("id, title, company, location, salary_min_ngwee, closing_date")
            .eq("is_active", True)
            .eq("employment_type", "internship")
            .gte("created_at", day_ago)
            .order("created_at", desc=True)
            .limit(10)
            .execute()
        )
        insights["graduate_jobs_today"] = grad_jobs.data or []
    except Exception:
        insights["graduate_jobs_today"] = []

    try:
        closing_soon = (
            supabase.table("jobs")
            .select("id, title, company, location, closing_date")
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
        insights["closing_this_week"] = closing_soon.data or []
    except Exception:
        insights["closing_this_week"] = []

    try:
        latest_jobs = (
            supabase.table("jobs")
            .select("id, title, company, location, created_at")
            .eq("is_active", True)
            .order("created_at", desc=True)
            .limit(10)
            .execute()
        )
        insights["latest_jobs"] = latest_jobs.data or []
    except Exception:
        insights["latest_jobs"] = []

    try:
        ngo_jobs = (
            supabase.table("jobs")
            .select("id, title, company, location, salary_max_ngwee")
            .eq("is_active", True)
            .ilike("company", "%NGO%")
            .gte("created_at", month_ago)
            .order("salary_max_ngwee", desc=True)
            .limit(5)
            .execute()
        )
        insights["top_ngo_jobs_month"] = ngo_jobs.data or []
    except Exception:
        insights["top_ngo_jobs_month"] = []

    try:
        gov_jobs = (
            supabase.table("jobs")
            .select("id, title, company, location")
            .eq("is_active", True)
            .or_("company.ilike.%government%,company.ilike.%ministry%,title.ilike.%government%")
            .gte("created_at", day_ago)
            .limit(10)
            .execute()
        )
        insights["government_jobs_today"] = gov_jobs.data or []
    except Exception:
        insights["government_jobs_today"] = []

    try:
        signups_week = (
            supabase.table("referral_events")
            .select("id", count="exact")
            .gte("created_at", week_ago)
            .execute()
        )
        insights["referral_signups_this_week"] = signups_week.count or 0
    except Exception:
        insights["referral_signups_this_week"] = 0

    insights["social_hooks"] = _build_social_hooks(insights)
    return insights


def _build_social_hooks(data: dict[str, Any]) -> list[str]:
    """Ready-to-post one-liners for WhatsApp Channel / Facebook Groups."""
    hooks: list[str] = []
    apps = int(data.get("applications_this_week") or 0)
    if apps > 0:
        hooks.append(f"{apps} people tracked job applications on ZedApply this week.")
    new_today = int(data.get("new_jobs_today") or 0)
    if new_today > 0:
        hooks.append(f"{new_today} new jobs posted in Zambia today on ZedApply.")
    closing = data.get("closing_this_week") or []
    if closing:
        hooks.append(
            f"{len(closing)} roles close this week — see deadlines at zedapply.com/jobs"
        )
    top = data.get("latest_jobs") or []
    if top:
        title = (top[0].get("title") or "a hot role") if isinstance(top[0], dict) else "a hot role"
        hooks.append(f"Latest job on ZedApply: {title}. Browse at zedapply.com/jobs")
    refs = int(data.get("referral_signups_this_week") or 0)
    if refs > 0:
        hooks.append(f"{refs} friends joined ZedApply via referrals this week.")
    return hooks
