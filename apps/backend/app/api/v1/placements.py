"""Public placement feeds — apprenticeships, internships, industrial attachments."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from supabase import Client

from app.core.deps import get_supabase
from app.services.job_publication import PUBLIC_JOBS_OR_FILTER

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/placements", tags=["Placements"])

_PLACEMENT_COLUMNS = (
    "id, title, company, location, employment_type, "
    "work_arrangement, salary_min, salary_max, currency, "
    "closing_date, source_url, apply_url, created_at"
)

_MAX_LIMIT = 100


async def _list_by_type(
    employment_type: str,
    *,
    location: str | None,
    q: str | None,
    limit: int,
    offset: int,
    supabase: Client,
) -> dict:
    query = (
        supabase.table("jobs")
        .select(_PLACEMENT_COLUMNS, count="exact")
        .eq("is_active", True)
        .eq("employment_type", employment_type)
        .eq("is_review_required", False)
        .or_(PUBLIC_JOBS_OR_FILTER)
    )
    if location:
        query = query.ilike("location", f"%{location}%")
    if q:
        query = query.or_(f"title.ilike.%{q}%,company.ilike.%{q}%")
    res = (
        query.order("posted_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
    )
    return {
        "items": res.data or [],
        "total": int(res.count or 0),
        "offset": offset,
        "limit": limit,
        "employment_type": employment_type,
    }


@router.get("/apprenticeships")
async def list_apprenticeships(
    location: str | None = Query(None),
    q: str | None = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=_MAX_LIMIT),
    offset: int = Query(0, ge=0),
    supabase: Client = Depends(get_supabase),
):
    return await _list_by_type(
        "apprenticeship",
        location=location,
        q=q,
        limit=limit,
        offset=offset,
        supabase=supabase,
    )


@router.get("/internships")
async def list_placement_internships(
    location: str | None = Query(None),
    q: str | None = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=_MAX_LIMIT),
    offset: int = Query(0, ge=0),
    supabase: Client = Depends(get_supabase),
):
    return await _list_by_type(
        "internship",
        location=location,
        q=q,
        limit=limit,
        offset=offset,
        supabase=supabase,
    )


@router.get("/industrial-attachments")
async def list_industrial_attachments(
    location: str | None = Query(None),
    q: str | None = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=_MAX_LIMIT),
    offset: int = Query(0, ge=0),
    supabase: Client = Depends(get_supabase),
):
    return await _list_by_type(
        "industrial_attachment",
        location=location,
        q=q,
        limit=limit,
        offset=offset,
        supabase=supabase,
    )
