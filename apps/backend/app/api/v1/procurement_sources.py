"""Public procurement sources endpoints (PR Y1b).

GET /procurement-sources         — list of active tender-issuing organisations.
GET /procurement-sources/{slug}  — detail.

Anonymous shape excludes contact_email, scraping_difficulty, notes.
Admin shape (separate router) returns those.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase
from app.schemas.companies import (
    ProcurementSourceListResponse,
    ProcurementSourcePublic,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/procurement-sources", tags=["Procurement Sources"])

_PROCSRC_LIST_MAX_LIMIT = 100

_PROCSRC_PUBLIC_COLUMNS = (
    "id, name, slug, industry, provinces, districts, website, "
    "tender_url, grant_url, supplier_registration_url, "
    "opportunity_types, update_frequency, priority_score, "
    "is_active, created_at, updated_at"
)


@router.get("", response_model=ProcurementSourceListResponse)
async def list_procurement_sources(
    industry: str | None = Query(None),
    province: str | None = Query(None),
    opportunity_type: str | None = Query(
        None,
        description="One of e.g. Tenders, EOI, Consultancy, Accreditation.",
    ),
    q: str | None = Query(None, max_length=200, description="Free-text name search."),
    offset: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=_PROCSRC_LIST_MAX_LIMIT),
    supabase: Client = Depends(get_supabase),
) -> ProcurementSourceListResponse:
    """Public list. Sorted by priority_score DESC."""
    query = (
        supabase.table("procurement_sources")
        .select(_PROCSRC_PUBLIC_COLUMNS, count="estimated")
        .eq("is_active", True)
    )
    if industry:
        query = query.eq("industry", industry)
    if province:
        query = query.contains("provinces", [province])
    if opportunity_type:
        query = query.contains("opportunity_types", [opportunity_type])
    if q:
        needle = q.replace("%", "").replace("*", "").strip()
        if needle:
            pattern = f"%{needle}%"
            query = query.ilike("name", pattern)

    query = query.order("priority_score", desc=True).range(offset, offset + limit - 1)
    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("procurement_sources list query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Procurement sources directory is temporarily unavailable.",
        ) from exc

    rows = res.data or []
    total = res.count if hasattr(res, "count") and isinstance(res.count, int) else None
    next_offset = offset + limit if len(rows) == limit else None
    items = [ProcurementSourcePublic(**r) for r in rows]
    return ProcurementSourceListResponse(items=items, next_offset=next_offset, total=total)


@router.get("/{slug}", response_model=ProcurementSourcePublic)
async def get_procurement_source_by_slug(
    slug: str,
    supabase: Client = Depends(get_supabase),
) -> ProcurementSourcePublic:
    try:
        res = (
            supabase.table("procurement_sources")
            .select(_PROCSRC_PUBLIC_COLUMNS)
            .eq("slug", slug)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.exception("procurement_source detail query failed slug=%s", slug)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Procurement source page is temporarily unavailable.",
        ) from exc

    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    return ProcurementSourcePublic(**res.data[0])
