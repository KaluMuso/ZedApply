"""Public companies endpoints (PR Y1b).

GET /companies         — paginated, filterable list of active employers.
GET /companies/{slug}  — full detail. Anonymous sees public shape (no
                          email_contacts, no careers_page_url). Admins
                          see CompanyAdmin via the admin router.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase
from app.schemas.companies import (
    CompanyListResponse,
    CompanyPublic,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/companies", tags=["Companies"])

_COMPANY_LIST_MAX_LIMIT = 100

# Columns returned by the public list view. Excludes careers_page_url and
# email_contacts so an anonymous browse doesn't snowball private data.
_COMPANY_PUBLIC_COLUMNS = (
    "id, name, slug, industry, application_method, "
    "provinces, districts, employee_count_band, raw_employee_count, "
    "linkedin_url, facebook_url, website, vacancy_frequency, "
    "summary, logo_storage_path, is_active, created_at, updated_at"
)


@router.get("", response_model=CompanyListResponse)
async def list_companies(
    industry: str | None = Query(None, description="Exact industry match."),
    province: str | None = Query(
        None,
        description="One of the 10 Zambian provinces. Returns companies with "
        "this province in their `provinces` array.",
    ),
    employee_count_band: str | None = Query(
        None,
        description="micro / small / medium / large / very_large / unknown.",
    ),
    q: str | None = Query(None, max_length=200, description="Free-text name + summary search."),
    offset: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=_COMPANY_LIST_MAX_LIMIT),
    supabase: Client = Depends(get_supabase),
) -> CompanyListResponse:
    """Public list of employer profiles."""
    query = (
        supabase.table("companies")
        .select(_COMPANY_PUBLIC_COLUMNS, count="estimated")
        .eq("is_active", True)
    )
    if industry:
        query = query.eq("industry", industry)
    if province:
        # array contains
        query = query.contains("provinces", [province])
    if employee_count_band:
        query = query.eq("employee_count_band", employee_count_band)
    if q:
        needle = q.replace("%", "").replace("*", "").strip()
        if needle:
            pattern = f"%{needle}%"
            query = query.or_(f"name.ilike.{pattern},summary.ilike.{pattern}")

    query = query.order("name", desc=False).range(offset, offset + limit - 1)
    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("companies list query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Company directory is temporarily unavailable.",
        ) from exc

    rows = res.data or []
    total = res.count if hasattr(res, "count") and isinstance(res.count, int) else None
    next_offset = offset + limit if len(rows) == limit else None
    items = [CompanyPublic(**r) for r in rows]
    return CompanyListResponse(items=items, next_offset=next_offset, total=total)


@router.get("/{slug}", response_model=CompanyPublic)
async def get_company_by_slug(
    slug: str,
    supabase: Client = Depends(get_supabase),
) -> CompanyPublic:
    """Public detail. Uses CompanyPublic to omit email_contacts + careers_page_url."""
    try:
        res = (
            supabase.table("companies")
            .select(_COMPANY_PUBLIC_COLUMNS)
            .eq("slug", slug)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.exception("company detail query failed slug=%s", slug)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Company page is temporarily unavailable.",
        ) from exc

    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    return CompanyPublic(**res.data[0])
