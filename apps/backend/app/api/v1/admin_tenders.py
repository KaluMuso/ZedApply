"""Admin CSV import endpoint for tenders (PR Z5).

POST /admin/tenders/import-csv

Accepts multipart/form-data with a single `file` field. CSV schema is
documented in apps/backend/app/services/tenders_csv.py.

Dedup behaviour:
  - If Reference Number present → match on (procuring_entity, reference_number).
    Existing row found → UPDATE. None found → INSERT.
  - Else → fingerprint(procuring_entity, title, closing_date). Backend
    doesn't have a fingerprint column, so for the no-reference case we use
    a different strategy: SELECT by (procuring_entity, title, closing_date)
    triple; if found UPDATE, else INSERT.

Returns {inserted, updated, skipped, errors[]} — same shape as the
companies/procurement-sources endpoints so the frontend admin UI can
treat them uniformly.

Admin-gated via require_admin (superadmin OR admin role).

Limit: 5 MB CSV per upload — matches companies endpoint.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from supabase import Client

from app.core.deps import get_supabase, require_admin
from app.services.tenders_csv import (
    TenderRowError,
    iter_csv_rows,
    tender_row_to_upsert,
)
from app.services.tender_ingestion import ingest_tenders_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin Tenders"])

_MAX_CSV_BYTES = 5 * 1024 * 1024


class _TenderImportErrorItem(BaseModel):
    index: int
    title: str | None = None
    reason: str


class _TenderImportResponse(BaseModel):
    inserted: int
    updated: int
    skipped: int
    errors: list[_TenderImportErrorItem]


async def _read_csv_payload(file: UploadFile) -> bytes:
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


def _upsert_tender(supabase: Client, payload: dict) -> str:
    """Upsert by reference_number (preferred) or (procuring_entity, title, closing_date).

    Returns 'inserted' | 'updated'. Raises on DB error.
    """
    reference_number = payload.get("reference_number")
    procuring_entity = payload["procuring_entity"]

    if reference_number:
        existing = (
            supabase.table("tenders")
            .select("id")
            .eq("procuring_entity", procuring_entity)
            .eq("reference_number", reference_number)
            .limit(1)
            .execute()
        )
    else:
        # Fall back to (procuring_entity, title, closing_date) triple.
        existing = (
            supabase.table("tenders")
            .select("id")
            .eq("procuring_entity", procuring_entity)
            .eq("title", payload["title"])
            .eq("closing_date", payload["closing_date"])
            .limit(1)
            .execute()
        )

    if existing.data:
        row_id = existing.data[0]["id"]
        upd = supabase.table("tenders").update(payload).eq("id", row_id).execute()
        if not upd.data:
            raise RuntimeError("UPDATE returned empty.")
        return "updated"

    ins = supabase.table("tenders").insert(payload).execute()
    if not ins.data:
        raise RuntimeError("INSERT returned empty.")
    return "inserted"


@router.post("/tenders/import-csv", response_model=_TenderImportResponse)
async def import_tenders_csv(
    file: UploadFile = File(..., description="Tenders CSV (see tenders_csv.py for schema)."),
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> _TenderImportResponse:
    raw = await _read_csv_payload(file)

    inserted = 0
    updated = 0
    skipped = 0
    errors: list[_TenderImportErrorItem] = []

    for idx, row in enumerate(iter_csv_rows(raw)):
        try:
            payload = tender_row_to_upsert(row)
        except TenderRowError as exc:
            skipped += 1
            errors.append(
                _TenderImportErrorItem(
                    index=idx,
                    title=(row.get("Title") or "").strip() or None,
                    reason=str(exc)[:300],
                )
            )
            continue

        try:
            result = _upsert_tender(supabase, payload)
            if result == "inserted":
                inserted += 1
            else:
                updated += 1
        except Exception as exc:  # pragma: no cover — DB-only path
            logger.exception(
                "tender upsert failed title=%s entity=%s",
                payload.get("title"),
                payload.get("procuring_entity"),
            )
            errors.append(
                _TenderImportErrorItem(
                    index=idx,
                    title=payload.get("title"),
                    reason=str(exc)[:300],
                )
            )

    return _TenderImportResponse(
        inserted=inserted, updated=updated, skipped=skipped, errors=errors
    )


class _TenderIngestPipelineRequest(BaseModel):
    source_slug: str | None = None


@router.post("/tenders/ingest-pipeline")
async def trigger_tender_ingest_pipeline(
    payload: _TenderIngestPipelineRequest,
    background_tasks: BackgroundTasks,
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Trigger the automated end-to-end tender ingestion pipeline."""
    if payload.source_slug:
        # Run synchronously for a single source
        return await ingest_tenders_pipeline(supabase, payload.source_slug)
    
    # Run in background for bulk
    async def _bg_task() -> None:
        try:
            await ingest_tenders_pipeline(supabase, None)
        except Exception as exc:
            logger.exception("Background tender ingestion failed: %s", exc)

    background_tasks.add_task(_bg_task)
    return {"status": "queued", "message": "Bulk ingestion pipeline started in the background."}

