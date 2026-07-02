"""Admin CSV import endpoints for companies + procurement_sources (PR Y1b).

POST /admin/companies/import-csv
POST /admin/procurement-sources/import-csv

Both accept multipart/form-data with a single `file` field. The CSV
schema is the one Kaluba's curated batches use:

  Careers CSV (companies):
    Company Name, Career Page URL, Application Method, Industry,
    Province(s), District(s), Company Size, Email Contacts,
    LinkedIn Page, Facebook Page, Website, Vacancy Frequency, Summary

  Tenders CSV (procurement_sources):
    Organization Name, Tender URL, Grant URL, Supplier Registration URL,
    Industry, Province, District, Contact Email, Website,
    Opportunity Type, Scraping Difficulty, Update Frequency,
    Priority Score, Notes

Upsert behaviour:
  - Match on slug (auto-generated from name).
  - If slug already exists → UPDATE.
  - Else INSERT.
  - Returns {inserted, updated, skipped, errors[]}.

Limit: 5 MB CSV (a row count cap is unnecessary at this scale).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool
from supabase import Client

from app.core.deps import get_supabase, require_admin
from app.schemas.companies import CsvImportErrorItem, CsvImportResponse
from app.services.companies_csv import (
    company_row_to_upsert,
    iter_csv_rows,
    procurement_source_row_to_upsert,
)
from app.services.company_logo import resolve_company_logo_url

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin Companies"])

_MAX_CSV_BYTES = 5 * 1024 * 1024
_COMPANY_LOGOS_BUCKET = "company-logos"
_MAX_LOGO_BYTES = 2 * 1024 * 1024
_ACCEPTED_LOGO_TYPES = frozenset(
    {"image/jpeg", "image/png", "image/webp", "image/svg+xml"}
)


async def _read_csv_payload(file: UploadFile) -> bytes:
    """Read + bound-check the uploaded CSV."""
    if file.content_type and "csv" not in (file.content_type or "").lower() and not (
        file.filename or ""
    ).lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Expected a .csv file (text/csv).",
        )
    raw = await file.read()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty CSV upload.",
        )
    if len(raw) > _MAX_CSV_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"CSV exceeds {_MAX_CSV_BYTES // (1024 * 1024)} MB.",
        )
    return raw


def _upsert_one(
    supabase: Client,
    table: str,
    payload: dict,
) -> str:
    """Upsert by slug. Returns 'inserted' | 'updated'.

    Two Supabase calls intentionally (SELECT for existence, then UPDATE
    or INSERT) so we can give the admin a clean inserted/updated tally.
    PostgREST's `upsert(on_conflict=...)` would lose that signal.
    """
    slug = payload["slug"]
    if not slug:
        raise ValueError("Slug missing — name is required.")

    existing = (
        supabase.table(table)
        .select("id")
        .eq("slug", slug)
        .limit(1)
        .execute()
    )
    if existing.data:
        row_id = existing.data[0]["id"]
        upd = (
            supabase.table(table)
            .update(payload)
            .eq("id", row_id)
            .execute()
        )
        if not upd.data:
            raise RuntimeError("UPDATE returned empty.")
        return "updated"

    ins = supabase.table(table).insert(payload).execute()
    if not ins.data:
        raise RuntimeError("INSERT returned empty.")
    return "inserted"


@router.post("/companies/import-csv", response_model=CsvImportResponse)
async def import_companies_csv(
    file: UploadFile = File(..., description="Careers CSV (Company Name header required)."),
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> CsvImportResponse:
    raw = await _read_csv_payload(file)

    inserted = 0
    updated = 0
    skipped = 0
    errors: list[CsvImportErrorItem] = []

    for idx, row in enumerate(iter_csv_rows(raw)):
        payload = company_row_to_upsert(row)
        if payload is None:
            skipped += 1
            errors.append(
                CsvImportErrorItem(
                    index=idx,
                    reason="Empty Company Name — row skipped.",
                )
            )
            continue
        try:
            result = _upsert_one(supabase, "companies", payload)
            if result == "inserted":
                inserted += 1
            else:
                updated += 1
        except Exception as exc:
            logger.exception("company upsert failed name=%s", payload.get("name"))
            errors.append(
                CsvImportErrorItem(
                    index=idx,
                    name=payload.get("name"),
                    reason=str(exc)[:300],
                )
            )

    return CsvImportResponse(
        inserted=inserted, updated=updated, skipped=skipped, errors=errors
    )


@router.post("/companies/{slug}/logo")
async def upload_company_logo(
    slug: str,
    file: UploadFile = File(..., description="Company logo (JPEG, PNG, WebP, or SVG)."),
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Upload or replace a company logo in the public company-logos bucket."""
    content_type = (file.content_type or "").lower()
    if content_type not in _ACCEPTED_LOGO_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Logo must be JPEG, PNG, WebP, or SVG.",
        )

    logo_bytes = await file.read()
    if not logo_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty logo upload.")
    if len(logo_bytes) > _MAX_LOGO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Logo exceeds {_MAX_LOGO_BYTES // (1024 * 1024)} MB limit.",
        )

    company_res = (
        supabase.table("companies")
        .select("id, slug, website, logo_storage_path")
        .eq("slug", slug)
        .limit(1)
        .execute()
    )
    if not company_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    company = company_res.data[0]

    ext_by_type = {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "image/svg+xml": "svg",
    }
    ext = ext_by_type.get(content_type, "bin")
    storage_path = f"{slug}/logo.{ext}"
    old_path = company.get("logo_storage_path")

    if old_path and old_path != storage_path and not str(old_path).startswith("http"):
        try:
            supabase.storage.from_(_COMPANY_LOGOS_BUCKET).remove([old_path])
        except Exception as e:
            logger.warning("old company logo cleanup failed (%s): %s", old_path, e)

    try:
        await run_in_threadpool(
            supabase.storage.from_(_COMPANY_LOGOS_BUCKET).upload,
            storage_path,
            logo_bytes,
            {"content-type": content_type, "upsert": "true"},
        )
    except Exception as exc:
        logger.exception("company logo upload failed slug=%s", slug)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not upload logo to storage.",
        ) from exc

    try:
        supabase.table("companies").update({"logo_storage_path": storage_path}).eq(
            "id", company["id"]
        ).execute()
    except Exception as exc:
        try:
            supabase.storage.from_(_COMPANY_LOGOS_BUCKET).remove([storage_path])
        except Exception as e:
            logger.warning("logo rollback removal failed (%s): %s", storage_path, e)
        logger.exception("companies.logo_storage_path update failed slug=%s", slug)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save logo path.",
        ) from exc

    logo_url = resolve_company_logo_url(
        logo_storage_path=storage_path,
        website=company.get("website"),
        supabase=supabase,
    )
    return {"storage_path": storage_path, "logo_url": logo_url}


@router.post(
    "/procurement-sources/import-csv",
    response_model=CsvImportResponse,
)
async def import_procurement_sources_csv(
    file: UploadFile = File(..., description="Tenders CSV (Organization Name header required)."),
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> CsvImportResponse:
    raw = await _read_csv_payload(file)

    inserted = 0
    updated = 0
    skipped = 0
    errors: list[CsvImportErrorItem] = []

    for idx, row in enumerate(iter_csv_rows(raw)):
        payload = procurement_source_row_to_upsert(row)
        if payload is None:
            skipped += 1
            errors.append(
                CsvImportErrorItem(
                    index=idx,
                    reason="Empty Organization Name — row skipped.",
                )
            )
            continue
        try:
            result = _upsert_one(supabase, "procurement_sources", payload)
            if result == "inserted":
                inserted += 1
            else:
                updated += 1
        except Exception as exc:
            logger.exception(
                "procurement_source upsert failed name=%s", payload.get("name")
            )
            errors.append(
                CsvImportErrorItem(
                    index=idx,
                    name=payload.get("name"),
                    reason=str(exc)[:300],
                )
            )

    return CsvImportResponse(
        inserted=inserted, updated=updated, skipped=skipped, errors=errors
    )
