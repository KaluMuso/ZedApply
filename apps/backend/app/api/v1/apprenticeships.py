"""Apprenticeship, internship, and industrial attachment job feed."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase
from app.schemas.institutions import ApprenticeshipJobRow, ApprenticeshipListResponse
from app.services.job_publication import PUBLIC_JOBS_OR_FILTER

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/apprenticeships", tags=["Apprenticeships"])

_COLUMNS = (
    "id, title, company, location, employment_type, "
    "closing_date, apply_url, created_at"
)

_PLACEMENT_TYPES = (
    "internship", "apprenticeship", "industrial_attachment",
    "graduate_placement", "part_time", "temporary",
)

_MAX_LIMIT = 100


@router.get("", response_model=ApprenticeshipListResponse)
async def list_apprenticeships(
    location: str | None = Query(None, max_length=100),
    employment_type: str | None = Query(
        None,
        description="Filter: apprenticeship, internship, industrial_attachment, graduate_placement",
    ),
    q: str | None = Query(None, max_length=200),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=_MAX_LIMIT),
    supabase: Client = Depends(get_supabase),
):
    """Public feed of apprenticeship and placement opportunities."""
    query = (
        supabase.table("jobs")
        .select(_COLUMNS, count="estimated")
        .eq("is_active", True)
        .eq("is_review_required", False)
        .or_(PUBLIC_JOBS_OR_FILTER)
    )
    if employment_type:
        query = query.eq("employment_type", employment_type)
    else:
        query = query.in_("employment_type", list(_PLACEMENT_TYPES))

    if location:
        pattern = f"%{location.replace('%', '').strip()}%"
        query = query.ilike("location", pattern)
    if q:
        needle = q.replace("%", "").strip()
        if needle:
            pattern = f"%{needle}%"
            query = query.or_(f"title.ilike.{pattern},company.ilike.{pattern}")

    query = query.order("closing_date", desc=False).range(offset, offset + limit - 1)
    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("apprenticeships list failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Apprenticeship list is temporarily unavailable.",
        ) from exc

    items = [ApprenticeshipJobRow.model_validate(r) for r in (res.data or [])]
    total = res.count if hasattr(res, "count") and isinstance(res.count, int) else None
    next_offset = offset + limit if len(items) == limit else None
    return ApprenticeshipListResponse(items=items, next_offset=next_offset, total=total)
