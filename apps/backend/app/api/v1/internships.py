"""Dedicated /internships endpoint (PR U1).

Returns active jobs with employment_type='internship'. Same shape as
the /jobs list, just pre-filtered, so the frontend can reuse the
existing JobCard rendering for /internships.

Adds a tiny convenience filter `?verified_only=true` that will (in a
follow-up PR) only return internships flagged as student-friendly — for
now it has no effect because we don't yet tag postings as student-only
on the jobs table. Wired now so frontend can adopt the query param
without a contract change later.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internships", tags=["Internships"])

# Same shape the /jobs list returns. Pulled into a constant so
# JobCard.tsx doesn't drift between routes.
_INTERNSHIP_COLUMNS = (
    "id, title, company, location, province, employment_type, "
    "work_arrangement, salary_min, salary_max, currency, salary_text, "
    "closing_date, source_url, apply_url, created_at"
)

_INTERNSHIPS_MAX_LIMIT = 100


@router.get("")
async def list_internships(
    province: str | None = Query(None),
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
    if province:
        query = query.eq("province", province)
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
