"""Public university directory (PR U2).

GET /universities ΓÇö autocomplete/list for student onboarding.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase
from app.schemas.universities import UniversityListResponse, UniversityPublic

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/universities", tags=["Universities"])

_LIST_MAX = 50
_COLUMNS = "id, name, slug, short_name, type, province, city, website"


@router.get("", response_model=UniversityListResponse)
async def list_universities(
    q: str | None = Query(None, max_length=200, description="Search by name or short name."),
    province: str | None = Query(None, max_length=80),
    offset: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=_LIST_MAX),
    supabase: Client = Depends(get_supabase),
) -> UniversityListResponse:
    """Active universities for student onboarding pickers."""
    query = (
        supabase.table("universities")
        .select(_COLUMNS, count="estimated")
        .eq("is_active", True)
    )
    if province:
        query = query.eq("province", province)
    if q:
        needle = q.replace("%", "").replace("*", "").strip()
        if needle:
            pattern = f"%{needle}%"
            query = query.or_(
                f"name.ilike.{pattern},short_name.ilike.{pattern},city.ilike.{pattern}"
            )
    query = query.order("name", desc=False).range(offset, offset + limit - 1)
    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("universities list failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="University directory is temporarily unavailable.",
        ) from exc

    rows = res.data or []
    total = res.count if hasattr(res, "count") and isinstance(res.count, int) else None
    next_offset = offset + limit if len(rows) == limit else None
    return UniversityListResponse(
        items=[UniversityPublic(**row) for row in rows],
        next_offset=next_offset,
        total=total,
    )