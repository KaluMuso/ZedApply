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
    CompanyJobsResponse,
    CompanyListResponse,
    CompanyPublic,
)
from app.schemas.jobs import Job
from app.services.job_publication import PUBLIC_JOBS_OR_FILTER
from app.services.job_visibility import CLOSED_FEED_STATUSES
from app.services.company_logo import resolve_company_logo_url

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/companies", tags=["Companies"])

_COMPANY_LIST_MAX_LIMIT = 100

# Per-bucket cap for the company profile job lists. A single employer page
# never needs to render hundreds of rows; this keeps the PostgREST payload
# comfortably inside the free-tier Cloudflare Worker budget (the same 1101
# concern documented in jobs.list_jobs).
_COMPANY_JOBS_MAX_LIMIT = 50

# Columns returned by the public list view. Excludes careers_page_url and
# email_contacts so an anonymous browse doesn't snowball private data.
_COMPANY_PUBLIC_COLUMNS = (
    "id, name, slug, industry, application_method, "
    "provinces, districts, employee_count_band, raw_employee_count, "
    "linkedin_url, facebook_url, website, vacancy_frequency, "
    "summary, logo_storage_path, is_active, created_at, updated_at"
)


def _company_public(row: dict, supabase: Client) -> CompanyPublic:
    logo_url = resolve_company_logo_url(
        logo_storage_path=row.get("logo_storage_path"),
        website=row.get("website"),
        supabase=supabase,
    )
    return CompanyPublic(**{**row, "logo_url": logo_url})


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
    items = [_company_public(r, supabase) for r in rows]
    return CompanyListResponse(items=items, next_offset=next_offset, total=total)


@router.get("/sitemap")
async def list_companies_for_sitemap(supabase: Client = Depends(get_supabase)):
    """Slug-only export of active companies for sitemap generation."""
    rows = (
        supabase.table("companies")
        .select("slug, updated_at, created_at")
        .eq("is_active", True)
        .order("updated_at", desc=True)
        .limit(50000)
        .execute()
    )
    return {
        "slugs": [
            {
                "slug": r["slug"],
                "lastmod": r.get("updated_at") or r.get("created_at"),
            }
            for r in (rows.data or [])
        ]
    }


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
    return _company_public(res.data[0], supabase)


def _hydrate_company_jobs(supabase: Client, rows: list[dict]) -> list[Job]:
    """Attach skill names to flat jobs_user_facing rows and build Job models.

    Mirrors jobs.list_jobs: the main query stays flat (no embedded
    job_skills join, which can blow the CF Worker budget) and skills are
    fetched in a single follow-up ``.in_("job_id", [...])`` call. A failure
    there degrades to empty skill lists rather than dropping the whole page.
    """
    if not rows:
        return []

    skills_by_job: dict[str, list[str]] = {}
    try:
        sk_res = (
            supabase.table("job_skills")
            .select("job_id, skills(name)")
            .in_("job_id", [r["id"] for r in rows])
            .execute()
        )
        for sk in sk_res.data or []:
            skill_obj = sk.get("skills") if isinstance(sk, dict) else None
            name = skill_obj.get("name") if isinstance(skill_obj, dict) else None
            if name:
                skills_by_job.setdefault(sk["job_id"], []).append(name)
    except Exception:  # pragma: no cover - skills are metadata, not load-bearing
        logger.warning("company jobs: skills lookup failed; returning empty skill lists", exc_info=True)

    jobs: list[Job] = []
    for row in rows:
        row.pop("job_skills", None)
        skills_list = skills_by_job.get(row["id"], [])
        row["skills_required"] = skills_list
        row["skills"] = skills_list
        jobs.append(Job(**row))
    return jobs


@router.get("/{slug}/jobs", response_model=CompanyJobsResponse)
async def get_company_jobs(
    slug: str,
    limit: int = Query(
        _COMPANY_JOBS_MAX_LIMIT,
        ge=1,
        le=_COMPANY_JOBS_MAX_LIMIT,
        description="Max rows returned per bucket (open / closed).",
    ),
    supabase: Client = Depends(get_supabase),
) -> CompanyJobsResponse:
    """Publicly-listable jobs for a company, split into open vs closed.

    Drives the company profile page's "Open roles" and "Closed roles"
    sections. Applies the same publish gate as the main /jobs feed
    (``PUBLIC_JOBS_OR_FILTER`` + ``is_review_required = false``) so a
    company page never surfaces a row the public feed would hide.
    """
    company_res = (
        supabase.table("companies")
        .select(_COMPANY_PUBLIC_COLUMNS)
        .eq("slug", slug)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    if not company_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    company = company_res.data[0]
    company_id = company["id"]

    def _fetch(statuses: list[str]) -> list[dict]:
        try:
            res = (
                supabase.table("jobs_user_facing")
                .select("*, companies(slug)")
                .eq("company_id", company_id)
                .eq("is_review_required", False)
                .or_(PUBLIC_JOBS_OR_FILTER)
                .in_("visibility_status", statuses)
                .order("posted_at", desc=True)
                .limit(limit)
                .execute()
            )
            return res.data or []
        except Exception:
            logger.exception("company jobs query failed slug=%s statuses=%s", slug, statuses)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Company jobs are temporarily unavailable.",
            )

    open_rows = _fetch(["open"])
    closed_rows = _fetch(list(CLOSED_FEED_STATUSES))

    open_jobs = _hydrate_company_jobs(supabase, open_rows)
    closed_jobs = _hydrate_company_jobs(supabase, closed_rows)

    return CompanyJobsResponse(
        company=_company_public(company, supabase),
        open_jobs=open_jobs,
        closed_jobs=closed_jobs,
        open_count=len(open_jobs),
        closed_count=len(closed_jobs),
    )
