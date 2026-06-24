"""Behavior-based growth insights for n8n content automation.

Aggregates anonymized job-market signals safe to publish as social content:
"127 people applied for accounting jobs this week", "Top 10 most viewed jobs", etc.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)

SITE_URL = "https://www.zedapply.com"


def _parse_ts(raw: Any) -> datetime | None:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


async def fetch_growth_insights(supabase: Client) -> dict[str, Any]:
    """Return shareable market insights for content automation."""
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    today = now.date()
    week_ahead = today + timedelta(days=7)

    insights: dict[str, Any] = {
        "generated_at": now.isoformat(),
        "site_url": SITE_URL,
        "apply_cta": "Apply on ZedApply — Zambia's AI job matcher",
    }

    # Active jobs count
    try:
        jobs_resp = (
            supabase.table("jobs")
            .select("id", count="exact")
            .eq("is_active", True)
            .execute()
        )
        insights["active_jobs"] = jobs_resp.count or len(jobs_resp.data or [])
    except Exception:
        logger.warning("growth insights: active_jobs query failed", exc_info=True)
        insights["active_jobs"] = 0

    # New jobs today
    try:
        new_today = (
            supabase.table("jobs")
            .select("id", count="exact")
            .eq("is_active", True)
            .gte("created_at", today.isoformat())
            .execute()
        )
        insights["new_jobs_today"] = new_today.count or len(new_today.data or [])
    except Exception:
        insights["new_jobs_today"] = 0

    # Jobs closing this week
    try:
        closing = (
            supabase.table("jobs")
            .select("id, title, company, location, closing_date, salary_min, salary_max")
            .eq("is_active", True)
            .gte("closing_date", today.isoformat())
            .lte("closing_date", week_ahead.isoformat())
            .order("closing_date")
            .limit(20)
            .execute()
        )
        closing_rows = [r for r in (closing.data or []) if isinstance(r, dict)]
        insights["jobs_closing_this_week"] = len(closing_rows)
        insights["closing_soon"] = [
            {
                "title": r.get("title"),
                "company": r.get("company"),
                "location": r.get("location"),
                "deadline": r.get("closing_date"),
                "url": f"{SITE_URL}/jobs/{r.get('id')}",
            }
            for r in closing_rows[:10]
        ]
    except Exception:
        insights["jobs_closing_this_week"] = 0
        insights["closing_soon"] = []

    # Top viewed jobs (from saved_jobs + matches as proxy)
    try:
        matches_week = (
            supabase.table("matches")
            .select("job_id, score, jobs(title, company, location)")
            .gte("created_at", week_ago.isoformat())
            .order("score", desc=True)
            .limit(500)
            .execute()
        )
        job_counts: dict[str, dict[str, Any]] = {}
        for row in matches_week.data or []:
            if not isinstance(row, dict):
                continue
            jid = str(row.get("job_id") or "")
            if not jid:
                continue
            nested = row.get("jobs") if isinstance(row.get("jobs"), dict) else {}
            if jid not in job_counts:
                job_counts[jid] = {
                    "job_id": jid,
                    "title": nested.get("title"),
                    "company": nested.get("company"),
                    "location": nested.get("location"),
                    "match_count": 0,
                    "url": f"{SITE_URL}/jobs/{jid}",
                }
            job_counts[jid]["match_count"] += 1

        top_viewed = sorted(
            job_counts.values(),
            key=lambda x: x["match_count"],
            reverse=True,
        )[:10]
        insights["top_matched_jobs_this_week"] = top_viewed
    except Exception:
        insights["top_matched_jobs_this_week"] = []

    # Location breakdown
    try:
        loc_resp = (
            supabase.table("jobs")
            .select("location")
            .eq("is_active", True)
            .not_.is_("location", "null")
            .limit(5000)
            .execute()
        )
        loc_counts: dict[str, int] = {}
        for row in loc_resp.data or []:
            if not isinstance(row, dict):
                continue
            loc = (row.get("location") or "").strip()
            if not loc:
                continue
            # Normalize to first city token
            city = loc.split(",")[0].strip()
            loc_counts[city] = loc_counts.get(city, 0) + 1
        insights["jobs_by_location"] = sorted(
            [{"location": k, "count": v} for k, v in loc_counts.items()],
            key=lambda x: x["count"],
            reverse=True,
        )[:15]
    except Exception:
        insights["jobs_by_location"] = []

    # Category/skill signals from job titles
    category_keywords = {
        "accounting": ["accountant", "accounting", "finance", "audit"],
        "engineering": ["engineer", "engineering", "technician"],
        "government": ["government", "ministry", "public service", "civil service"],
        "ngo": ["ngo", "non-profit", "nonprofit", "foundation", "charity"],
        "graduate": ["graduate", "graduate trainee", "entry level", "junior"],
        "internship": ["intern", "internship", "attachment"],
        "remote": ["remote", "work from home", "wfh"],
    }
    try:
        titles_resp = (
            supabase.table("jobs")
            .select("id, title, company, location, salary_min, salary_max")
            .eq("is_active", True)
            .limit(3000)
            .execute()
        )
        category_jobs: dict[str, list[dict[str, Any]]] = {
            k: [] for k in category_keywords
        }
        for row in titles_resp.data or []:
            if not isinstance(row, dict):
                continue
            title_lower = (row.get("title") or "").lower()
            for cat, keywords in category_keywords.items():
                if any(kw in title_lower for kw in keywords):
                    category_jobs[cat].append(
                        {
                            "title": row.get("title"),
                            "company": row.get("company"),
                            "location": row.get("location"),
                            "url": f"{SITE_URL}/jobs/{row.get('id')}",
                        }
                    )

        insights["category_counts"] = {
            cat: len(jobs) for cat, jobs in category_jobs.items()
        }
        insights["graduate_jobs_today"] = sum(
            1
            for j in category_jobs["graduate"]
            if j.get("title")
        )
        insights["internship_opportunities"] = category_jobs["internship"][:10]
        insights["highest_paying"] = _top_paying_jobs(titles_resp.data or [])
        insights["government_jobs"] = category_jobs["government"][:10]
        insights["ngo_jobs"] = category_jobs["ngo"][:10]
    except Exception:
        insights["category_counts"] = {}
        insights["graduate_jobs_today"] = 0
        insights["internship_opportunities"] = []
        insights["highest_paying"] = []
        insights["government_jobs"] = []
        insights["ngo_jobs"] = []

    # Content hooks — ready-made social post headlines
    insights["content_hooks"] = _build_content_hooks(insights)
    return insights


def _top_paying_jobs(rows: list[Any], *, limit: int = 10) -> list[dict[str, Any]]:
    paying: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        salary = row.get("salary_max") or row.get("salary_min")
        if not salary:
            continue
        paying.append(
            {
                "title": row.get("title"),
                "company": row.get("company"),
                "location": row.get("location"),
                "salary_max": salary,
                "url": f"{SITE_URL}/jobs/{row.get('id')}",
            }
        )
    paying.sort(key=lambda x: x.get("salary_max") or 0, reverse=True)
    return paying[:limit]


def _build_content_hooks(insights: dict[str, Any]) -> list[dict[str, str]]:
    """Generate ready-to-post social headlines from insights."""
    hooks: list[dict[str, str]] = []
    active = insights.get("active_jobs", 0)
    new_today = insights.get("new_jobs_today", 0)
    closing = insights.get("jobs_closing_this_week", 0)

    if new_today:
        hooks.append(
            {
                "platform": "all",
                "headline": f"{new_today} new job opportunities posted on ZedApply today",
                "cta": f"Browse all {active} open roles → {SITE_URL}/jobs",
            }
        )

    if closing:
        hooks.append(
            {
                "platform": "whatsapp",
                "headline": f"{closing} jobs closing this week in Zambia — don't miss out",
                "cta": f"See deadlines → {SITE_URL}/jobs?sort=closing",
            }
        )

    cat_counts = insights.get("category_counts") or {}
    for cat, label in [
        ("accounting", "accounting"),
        ("graduate", "graduate"),
        ("internship", "internship"),
        ("ngo", "NGO"),
        ("government", "government"),
    ]:
        count = cat_counts.get(cat, 0)
        if count:
            hooks.append(
                {
                    "platform": "facebook",
                    "headline": f"{count} {label} jobs available in Zambia right now",
                    "cta": f"Apply free → {SITE_URL}/jobs",
                }
            )

    top = insights.get("top_matched_jobs_this_week") or []
    if top:
        title = top[0].get("title") or "a top role"
        company = top[0].get("company") or "a leading employer"
        hooks.append(
            {
                "platform": "linkedin",
                "headline": f"Most matched job this week: {title} at {company}",
                "cta": f"Get your AI match score → {SITE_URL}",
            }
        )

    locs = insights.get("jobs_by_location") or []
    if locs:
        top_loc = locs[0]
        hooks.append(
            {
                "platform": "all",
                "headline": (
                    f"{top_loc['count']} jobs in {top_loc['location']} — "
                    f"Zambia's hottest hiring market"
                ),
                "cta": f"Jobs in {top_loc['location']} → {SITE_URL}/jobs/locations/{top_loc['location'].lower().replace(' ', '-')}",
            }
        )

    return hooks
