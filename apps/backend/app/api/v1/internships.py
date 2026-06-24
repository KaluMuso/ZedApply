"""Dedicated /internships endpoint (PR U1, fixed in PR X1).

Returns active jobs with employment_type='internship'. Same shape as
the /jobs list, just pre-filtered, so the frontend can reuse the
existing JobCard rendering for /internships.

PR X1: jobs table doesn't have `province` or `salary_text` columns
(those are tender fields). Dropped from select + removed the `province`
filter. Location is a free-text field already populated for most rows.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase
from app.services.job_publication import PUBLIC_JOBS_OR_FILTER

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internships", tags=["Internships"])

# Columns that actually exist on public.jobs (verified against
# information_schema 2026-06-15). If you add a job column and want it
# surfaced on the internships feed, append it here AND make sure JobCard
# knows how to render it.
_INTERNSHIP_COLUMNS = (
    "id, title, company, location, employment_type, "
    "work_arrangement, salary_min, salary_max, currency, "
    "closing_date, source_url, apply_url, created_at"
)

_INTERNSHIPS_MAX_LIMIT = 100


@router.get("/sitemap")
async def list_internships_for_sitemap(supabase: Client = Depends(get_supabase)):
    """ID-only export of active internship jobs for sitemap generation."""
    rows = (
        supabase.table("jobs")
        .select("id, updated_at, posted_at")
        .eq("is_active", True)
        .eq("employment_type", "internship")
        .eq("is_review_required", False)
        .or_(PUBLIC_JOBS_OR_FILTER)
        .order("posted_at", desc=True)
        .limit(50000)
        .execute()
    )
    return {
        "ids": [
            {
                "id": r["id"],
                "lastmod": r.get("updated_at") or r.get("posted_at"),
            }
            for r in (rows.data or [])
        ]
    }


@router.get("")
async def list_internships(
    location: str | None = Query(
        None,
        description=(
            "Free-text location substring filter (city or province). "
            "Replaces the original `province` param — jobs.province doesn't "
            "exist; location is a denormalised free-text field."
        ),
    ),
    q: str | None = Query(None, max_length=200, description="Free-text title/company search."),
    verified_only: bool = Query(
        False,
        description=(
            "Reserved for a follow-up: filter to student-friendly postings "
            "once we tag them. No-op today."
        ),
    ),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=_INTERNSHIPS_MAX_LIMIT),
    supabase: Client = Depends(get_supabase),
):
    """Public internship feed. No auth required."""
    query = (
        supabase.table("jobs")
        .select(_INTERNSHIP_COLUMNS, count="estimated")
        .eq("is_active", True)
        .eq("employment_type", "internship")
    )
    if location:
        # Substring match so "Lusaka" returns rows with "Lusaka", "Lusaka, Zambia", etc.
        pattern = f"%{location.replace('%', '').replace('*', '').strip()}%"
        if pattern != "%%":
            query = query.ilike("location", pattern)
    if q:
        needle = q.replace("%", "").replace("*", "").strip()
        if needle:
            pattern = f"%{needle}%"
            query = query.or_(f"title.ilike.{pattern},company.ilike.{pattern}")
    if verified_only:
        # No-op today; reserved for the student-friendly tag landing in a
        # follow-up PR. Implementing the param shape now means frontend
        # can adopt it without breaking when the filter goes live.
        pass

    query = query.order("closing_date", desc=False).range(offset, offset + limit - 1)
    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("internships list query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internship list is temporarily unavailable.",
        ) from exc

    rows = res.data or []
    total = res.count if hasattr(res, "count") and isinstance(res.count, int) else None
    next_offset = offset + limit if len(rows) == limit else None
    return {
        "items": rows,
        "next_offset": next_offset,
        "total": total,
    }
