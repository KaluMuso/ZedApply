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
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from supabase import Client

from app.core.deps import get_supabase, require_admin, require_admin_or_ingest_key
from app.services.tenders_csv import (
    TenderRowError,
    iter_csv_rows,
    tender_row_to_upsert,
    parse_authenticity_status,
)
from app.services.tender_pdf_extractor import (
    download_pdf,
    extract_text,
    extract_tenders_via_llm,
    upload_to_tender_docs,
)
from app.services.tender_ingestion import ingest_tenders_pipeline
import httpx
import re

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


def _upsert_tender_sync(supabase: Client, payload: dict) -> str:
    """Upsert by reference_number (preferred) or (procuring_entity, title, closing_date).

    Returns 'inserted' | 'updated'. Raises on DB error.
    """
    reference_number = payload.get("reference_number")
    procuring_entity = payload["procuring_entity"]

    if reference_number:
        existing = (
            supabase.table("tenders")
            .select("id, document_urls")
            .eq("procuring_entity", procuring_entity)
            .eq("reference_number", reference_number)
            .limit(1)
            .execute()
        )
    else:
        # Fall back to (procuring_entity, title, closing_date) triple.
        existing = (
            supabase.table("tenders")
            .select("id, document_urls")
            .eq("procuring_entity", procuring_entity)
            .eq("title", payload["title"])
            .eq("closing_date", payload["closing_date"])
            .limit(1)
            .execute()
        )

    if existing.data:
        row_id = existing.data[0]["id"]
        
        # Merge document_urls to prevent data loss
        existing_urls = existing.data[0].get("document_urls") or []
        new_urls = payload.get("document_urls") or []
        merged_urls = []
        for u in existing_urls + new_urls:
            if u not in merged_urls:
                merged_urls.append(u)
        payload["document_urls"] = merged_urls

        upd = supabase.table("tenders").update(payload).eq("id", row_id).execute()
        if not upd.data:
            raise RuntimeError("UPDATE returned empty.")
        return "updated"

    ins = supabase.table("tenders").insert(payload).execute()
    if not ins.data:
        raise RuntimeError("INSERT returned empty.")
    return "inserted"

async def _upsert_tender(supabase: Client, payload: dict) -> str:
    return await run_in_threadpool(_upsert_tender_sync, supabase, payload)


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
            result = await _upsert_tender(supabase, payload)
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

class TenderIngestPdfRequest(BaseModel):
    pdf_url: str
    procuring_entity: str | None = None
    override_province: str | None = None
    authenticity_status: str | None = None
    source_url_override: str | None = None

class TenderIngestResult(BaseModel):
    id: str | None = None
    title: str
    reference_number: str | None = None

class TenderIngestPdfResponse(BaseModel):
    inserted: int
    updated: int
    skipped: int
    errors: list[str]
    tenders: list[TenderIngestResult]

@router.post("/tenders/ingest-pdf", response_model=TenderIngestPdfResponse)
async def ingest_tender_pdf(
    body: TenderIngestPdfRequest,
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> TenderIngestPdfResponse:
    errors: list[str] = []
    tenders_out: list[TenderIngestResult] = []
    inserted = 0
    updated = 0
    skipped = 0

    try:
        pdf_bytes = await download_pdf(body.pdf_url)
    except Exception as exc:
        logger.error("ingest-pdf download failed: %s", exc)
        errors.append(f"Failed to download PDF: {exc}")
        return TenderIngestPdfResponse(
            inserted=0, updated=0, skipped=0, errors=errors, tenders=[]
        )
    
    try:
        text = await run_in_threadpool(extract_text, pdf_bytes)
    except Exception as exc:
        logger.error("ingest-pdf text extraction failed: %s", exc)
        errors.append(f"Failed to extract text: {exc}")
        return TenderIngestPdfResponse(
            inserted=0, updated=0, skipped=0, errors=errors, tenders=[]
        )
    
    if not text.strip():
        errors.append("PDF text extraction returned empty string.")
        return TenderIngestPdfResponse(
            inserted=0, updated=0, skipped=0, errors=errors, tenders=[]
        )

    try:
        source_url = body.source_url_override or body.pdf_url
        extracted_list = await extract_tenders_via_llm(text, source_url)
    except Exception as exc:
        logger.error("ingest-pdf LLM extraction failed: %s", exc)
        errors.append(f"LLM extraction failed: {exc}")
        return TenderIngestPdfResponse(
            inserted=0, updated=0, skipped=0, errors=errors, tenders=[]
        )
    
    if not extracted_list:
        errors.append("No tenders found in PDF")
        return TenderIngestPdfResponse(
            inserted=0, updated=0, skipped=0, errors=errors, tenders=[]
        )

    for tender_dict in extracted_list:
        if body.procuring_entity:
            tender_dict["procuring_entity"] = body.procuring_entity
            
        if body.override_province:
            tender_dict["province"] = body.override_province
            
        tender_dict["source_url"] = body.source_url_override or body.pdf_url
        
        # Admin defaults to unverified unless specified
        tender_dict["authenticity_status"] = parse_authenticity_status(body.authenticity_status)

        # Basic validation
        if not tender_dict.get("title") or not tender_dict.get("procuring_entity") or not tender_dict.get("closing_date") or not tender_dict.get("province"):
            skipped += 1
            errors.append(f"Skipped missing required fields: {tender_dict.get('title', 'Unknown Title')}")
            continue

        try:
            result = await _upsert_tender(supabase, tender_dict)
            if result == "inserted":
                inserted += 1
            else:
                updated += 1
                
            # Grab the id for upload
            
            def _fetch_existing():
                ref = tender_dict.get("reference_number")
                if ref:
                    return supabase.table("tenders").select("id, document_urls").eq("procuring_entity", tender_dict["procuring_entity"]).eq("reference_number", ref).limit(1).execute()
                else:
                    return supabase.table("tenders").select("id, document_urls").eq("procuring_entity", tender_dict["procuring_entity"]).eq("title", tender_dict["title"]).eq("closing_date", tender_dict["closing_date"]).limit(1).execute()

            res = await run_in_threadpool(_fetch_existing)
                
            if res.data:
                row_id = res.data[0]["id"]
                current_urls = res.data[0].get("document_urls") or []
                
                # Check if this PDF is already in document_urls to prevent duplicates
                already_has_pdf = False
                for doc in current_urls:
                    if doc.get("url") == body.pdf_url or (doc.get("url", "").startswith(f"tender-docs/{row_id}")):
                        already_has_pdf = True
                        break
                        
                if not already_has_pdf:
                    storage_path = await run_in_threadpool(
                        upload_to_tender_docs, supabase, pdf_bytes, row_id, tender_dict.get("title", "document")
                    )
                    current_urls.append({"name": "Bidding Document", "url": storage_path})
                    await run_in_threadpool(
                        lambda: supabase.table("tenders").update({"document_urls": current_urls}).eq("id", row_id).execute()
                    )

                tenders_out.append(TenderIngestResult(
                    id=row_id, 
                    title=tender_dict["title"], 
                    reference_number=tender_dict.get("reference_number")
                ))

        except Exception as exc:
            skipped += 1
            logger.exception("tender upsert failed from PDF")
            errors.append(f"DB Error for {tender_dict.get('title', 'Unknown')}: {exc}")

    return TenderIngestPdfResponse(
        inserted=inserted, updated=updated, skipped=skipped, errors=errors, tenders=tenders_out
    )

class ScrapeSourceResponse(BaseModel):
    source_id: str
    pdf_links_found: int
    tenders_inserted: int
    tenders_updated: int
    errors: list[str]

@router.post("/tenders/scrape-source/{source_id}", response_model=ScrapeSourceResponse)
async def scrape_source(
    source_id: str,
    _admin: dict = Depends(require_admin_or_ingest_key),
    supabase: Client = Depends(get_supabase),
) -> ScrapeSourceResponse:
    res = supabase.table("procurement_sources").select("id, name, tender_url").eq("id", source_id).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Source not found")
        
    source = res.data[0]
    tender_url = source.get("tender_url")
    if not tender_url:
        return ScrapeSourceResponse(
            source_id=source_id, pdf_links_found=0, tenders_inserted=0, tenders_updated=0, errors=["No tender_url"]
        )
        
    errors = []
    pdf_links = []

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=30,
            # Zambian gov/parastatal sites commonly 403 the default httpx UA.
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (compatible; ZedApplyTenderBot/1.0; "
                    "+https://www.zedapply.com)"
                ),
                "Accept": "text/html,application/xhtml+xml",
            },
        ) as client:
            resp = await client.get(tender_url)
            resp.raise_for_status()
            html = resp.text

            # Simple regex to find PDF links
            # We look for href="..." ending with .pdf (case insensitive)
            matches = re.findall(r'href=[\'"]([^\'"]+\.pdf)[\'"]', html, re.IGNORECASE)

            for link in matches:
                # Handle relative links
                if link.startswith("http"):
                    pdf_links.append(link)
                elif link.startswith("/"):
                    # construct absolute URL based on tender_url origin
                    from urllib.parse import urlparse
                    parsed = urlparse(tender_url)
                    pdf_links.append(f"{parsed.scheme}://{parsed.netloc}{link}")
                else:
                    # just append to tender_url
                    base = tender_url.rstrip("/")
                    pdf_links.append(f"{base}/{link}")

            # Remove duplicates, then keep only plausibly tender-related PDFs.
            # Before this filter, any stray PDF on the page (stats bulletins,
            # annual reports) was downloaded and LLM-processed for EVERY
            # source sharing the page — 46 sources point at the ZPPA portal,
            # so one bad footer link failed 46 times per run.
            pdf_links = sorted(set(pdf_links))
            keywords = ("tender", "procure", "bid", "rfq", "rfp", "eoi", "invitation")
            keyword_links = [
                link for link in pdf_links if any(k in link.lower() for k in keywords)
            ]
            if keyword_links:
                pdf_links = keyword_links
            pdf_links = pdf_links[:10]
    except Exception as exc:
        logger.error(f"Failed to scrape HTML from {tender_url}: {exc}")
        errors.append(f"Failed to fetch source HTML: {exc}")
        return ScrapeSourceResponse(
            source_id=source_id, pdf_links_found=0, tenders_inserted=0, tenders_updated=0, errors=errors
        )

    tenders_inserted = 0
    tenders_updated = 0
    
    # Process PDF links
    for pdf_link in pdf_links:
        # call ingest logic
        try:
            req = TenderIngestPdfRequest(
                pdf_url=pdf_link,
                procuring_entity=source["name"],
                source_url_override=tender_url
            )
            # Reusing the ingest handler logic
            result = await ingest_tender_pdf(req, _admin, supabase)
            tenders_inserted += result.inserted
            tenders_updated += result.updated
            errors.extend(result.errors)
        except Exception as exc:
            logger.error(f"Failed to ingest PDF {pdf_link}: {exc}")
            errors.append(f"Failed to ingest {pdf_link}: {exc}")
            
    # If no PDFs were found, we might want to pass the raw HTML text to the LLM (inline tenders).
    if not pdf_links:
        # Simple HTML tag stripping
        text = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        
        try:
            extracted_list = await extract_tenders_via_llm(text, tender_url)
            for tender_dict in extracted_list:
                tender_dict["procuring_entity"] = source["name"]
                tender_dict["source_url"] = tender_url
                tender_dict["authenticity_status"] = "unverified"
                # tenders.category is NOT NULL but the LLM often omits it for
                # inline listings — a null here 23502'd the whole insert
                # (Sentry ZEDCV-BACKEND-4B).
                if not tender_dict.get("category"):
                    tender_dict["category"] = "General"

                if not tender_dict.get("title") or not tender_dict.get("procuring_entity") or not tender_dict.get("closing_date") or not tender_dict.get("province"):
                    errors.append(f"Skipped missing required fields: {tender_dict.get('title')}")
                    continue

                # Pages often list historical awards; don't ingest tenders
                # that closed long ago (the LLM once returned a 2022 notice).
                try:
                    closing = datetime.fromisoformat(
                        str(tender_dict["closing_date"]).replace("Z", "+00:00")
                    )
                    if closing.tzinfo is None:
                        closing = closing.replace(tzinfo=timezone.utc)
                    if closing < datetime.now(timezone.utc) - timedelta(days=30):
                        errors.append(
                            f"Skipped stale tender (closed {closing.date()}): "
                            f"{tender_dict.get('title')}"
                        )
                        continue
                except ValueError:
                    errors.append(
                        f"Skipped unparseable closing_date: {tender_dict.get('title')}"
                    )
                    continue

                result = await _upsert_tender(supabase, tender_dict)
                if result == "inserted":
                    tenders_inserted += 1
                else:
                    tenders_updated += 1
        except Exception as exc:
            logger.error(f"Failed to extract inline tenders: {exc}")
            errors.append(f"Failed to extract inline tenders: {exc}")
            
    return ScrapeSourceResponse(
        source_id=source_id,
        pdf_links_found=len(pdf_links),
        tenders_inserted=tenders_inserted,
        tenders_updated=tenders_updated,
        errors=errors
    )

class ActiveSourceInfo(BaseModel):
    id: str
    tender_url: str
    # Nullable in the DB (migration 127); a single NULL row must not 500 the
    # whole active-sources list that the n8n tender pipeline depends on.
    priority_score: int | None = None

@router.get("/procurement-sources/active", response_model=list[ActiveSourceInfo])
async def list_active_procurement_sources(
    _admin: dict = Depends(require_admin_or_ingest_key),
    supabase: Client = Depends(get_supabase),
) -> list[ActiveSourceInfo]:
    res = supabase.table("procurement_sources").select("id, tender_url, priority_score").eq("is_active", True).not_.is_("tender_url", "null").execute()
    return [ActiveSourceInfo(**r) for r in res.data or []]

import uuid

class TenderIngestPipelineStartResponse(BaseModel):
    run_id: str
    status: str
    started_at: str
    sources_queued: int

class TenderIngestPipelineStatusResponse(BaseModel):
    run_id: str
    status: str
    started_at: str
    finished_at: str | None = None
    sources_queued: int
    tenders_inserted: int
    tenders_updated: int
    errors_count: int

@router.post("/tenders/ingest-pipeline", response_model=TenderIngestPipelineStartResponse)
async def start_ingest_pipeline(
    background_tasks: BackgroundTasks,
    _admin: dict = Depends(require_admin_or_ingest_key),
    supabase: Client = Depends(get_supabase),
):
    run_id = str(uuid.uuid4())
    
    # We need to know how many sources will be queued
    res = supabase.table("procurement_sources").select("id").eq("is_active", True).not_.is_("tender_url", "null").execute()
    sources_queued = len(res.data or [])

    from datetime import datetime, timezone
    started_at = datetime.now(timezone.utc).isoformat()

    # Pass run_id to the pipeline
    background_tasks.add_task(ingest_tenders_pipeline, supabase, None, run_id)

    return TenderIngestPipelineStartResponse(
        run_id=run_id,
        status="started",
        started_at=started_at,
        sources_queued=sources_queued
    )

@router.get("/tenders/ingest-pipeline/{run_id}", response_model=TenderIngestPipelineStatusResponse)
async def get_ingest_pipeline_status(
    run_id: str,
    _admin: dict = Depends(require_admin_or_ingest_key),
    supabase: Client = Depends(get_supabase),
):
    res = supabase.table("tender_ingestion_runs").select("*").eq("id", run_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Run not found")
        
    data = res.data[0]
    return TenderIngestPipelineStatusResponse(
        run_id=data["id"],
        status=data["status"],
        started_at=data["started_at"],
        finished_at=data.get("finished_at"),
        sources_queued=data.get("sources_queued", 0),
        tenders_inserted=data.get("tenders_inserted", 0),
        tenders_updated=data.get("tenders_updated", 0),
        errors_count=data.get("errors_count", 0)
    )
