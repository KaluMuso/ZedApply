"""End-to-end tender ingestion pipeline (Scrape -> PDF -> Gemini -> DB)."""
from __future__ import annotations

import asyncio
import hashlib
import io
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from fastapi.concurrency import run_in_threadpool
from PyPDF2 import PdfReader
from supabase import Client

from app.services.gemini_direct import generate_json
from app.services.tender_embeddings import ensure_tender_embedding
from app.services.tender_link_scraper import download_pdf, fetch_pdf_links
from app.services.tenders_csv import tender_row_to_upsert

logger = logging.getLogger(__name__)

# Extracted tenders whose closing date is older than this many days are
# skipped — procurement PDFs stay online long after the deadline passes.
STALE_CLOSED_DAYS = 30

# Schema for Gemini structured output
TENDER_LIST_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "tenders": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "Procuring Entity": {"type": "STRING", "description": "The name of the organization issuing the tender"},
                    "Reference Number": {"type": "STRING", "description": "The tender reference or circular number"},
                    "Title": {"type": "STRING", "description": "The title or subject of the tender"},
                    "Category": {"type": "STRING", "description": "E.g. Goods, Works, Consulting Services, Non-Consulting Services"},
                    "Description": {"type": "STRING", "description": "A brief description or scope of work"},
                    "Closing Date": {"type": "STRING", "description": "The deadline or closing date, in YYYY-MM-DD or DD-MMM-YYYY format"},
                    "Province": {"type": "STRING", "description": "The province(s) if specified, otherwise 'National'"},
                },
                "required": ["Procuring Entity", "Title", "Closing Date"],
            },
        }
    },
    "required": ["tenders"],
}

TENDER_EXTRACT_PROMPT = """You are an expert at extracting tender and procurement notices from official documents.
Below is the raw text extracted from a PDF document published by a procurement entity.

Extract all tender/procurement listings from this document. There may be a single tender, or multiple bundled tenders (e.g., a single advert listing 5 different reference numbers).
For each tender found, extract the following fields and return a JSON array under the key "tenders":
- "Procuring Entity": The name of the organization issuing the tender.
- "Reference Number": The specific reference number, circular number, or tender number. Leave empty if none.
- "Title": The title or subject of the tender.
- "Category": Goods, Works, Consulting Services, or Non-Consulting Services.
- "Description": A brief description of the scope of work or requirements.
- "Closing Date": The deadline for submission. Format as YYYY-MM-DD if possible.
- "Province": The province where the work is located. Default to 'National' if unspecified.

Return ONLY valid JSON matching the provided schema.

Raw Document Text:
-------------------
{text_content}
"""


def extract_text_from_pdf(pdf_bytes: bytes, max_pages: int = 20) -> str:
    """Extract text using PyPDF2, truncating after max_pages."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        parts = []
        for i, page in enumerate(reader.pages):
            if i >= max_pages:
                parts.append("\n[TRUNCATED: Exceeded max pages for text extraction]")
                break
            text = page.extract_text()
            if text:
                parts.append(text)
        extracted = "\n".join(parts).strip()
        if len(extracted) < 100:
            logger.warning("PDF extraction yielded very little text. May be a scanned document.")
        return extracted
    except Exception as exc:
        logger.warning("Failed to extract text from PDF: %s", exc)
        return ""


# Admin-owned moderation fields that a re-scrape must never overwrite: a
# tender deactivated or marked fraudulent by an admin must not be republished
# as active/unverified just because the source PDF is still online.
_ADMIN_MODERATION_FIELDS = (
    "is_active",
    "authenticity_status",
    "authenticity_notes",
    "procuring_entity_verified",
)


def _upsert_ingested_tender(supabase: Client, payload: dict) -> tuple[str, str]:
    """Upsert logic mirroring _upsert_tender from admin_tenders.py.

    Returns ("inserted" | "updated", tender_id) so callers can backfill the
    tender_embeddings row that matching depends on.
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

        # Never overwrite admin-owned moderation fields on re-scrape.
        payload = {
            k: v for k, v in payload.items() if k not in _ADMIN_MODERATION_FIELDS
        }

        upd = supabase.table("tenders").update(payload).eq("id", row_id).execute()
        if not upd.data:
            raise RuntimeError("UPDATE returned empty.")
        return "updated", row_id

    ins = supabase.table("tenders").insert(payload).execute()
    if not ins.data:
        raise RuntimeError("INSERT returned empty.")
    return "inserted", ins.data[0]["id"]


async def process_pdf(pdf_url: str, source_slug: str, supabase: Client) -> tuple[int, int, int]:
    """Download, mirror, extract, and upsert from a single PDF url.
    Returns (inserted_count, updated_count, errors_count) — failures at any
    stage count as errors instead of silently yielding zeros.
    """
    pdf_bytes = await download_pdf(pdf_url)
    if not pdf_bytes:
        return 0, 0, 1

    # Mirror to Supabase Storage and Extract Text synchronously in threadpool
    def _upload_and_extract() -> tuple[str, str]:
        file_hash = hashlib.sha256(pdf_bytes).hexdigest()[:16]
        parsed = urlparse(pdf_url)
        filename = (parsed.path.rsplit("/", 1)[-1] or "document.pdf").strip()
        if not filename.lower().endswith(".pdf"):
            filename = f"{filename}.pdf"
        storage_path = f"{source_slug}/{file_hash}-{filename}"
        url = pdf_url
        try:
            supabase.storage.from_("tenders").upload(
                storage_path, pdf_bytes, {"content-type": "application/pdf"}
            )
            url = supabase.storage.from_("tenders").get_public_url(storage_path)
        except Exception as exc:
            if "Duplicate" in str(exc):
                url = supabase.storage.from_("tenders").get_public_url(storage_path)
            else:
                logger.warning("PDF upload failed for %s: %s", storage_path, exc)
        ext_text = extract_text_from_pdf(pdf_bytes)
        return url, ext_text

    public_url, text = await run_in_threadpool(_upload_and_extract)
    if not text:
        logger.warning("No extractable text in PDF %s (scanned document?)", pdf_url)
        return 0, 0, 1

    # Gemini Extraction
    try:
        result = await generate_json(
            prompt=TENDER_EXTRACT_PROMPT.format(text_content=text[:100000]),
            schema=TENDER_LIST_SCHEMA,
            max_tokens=8192,
            feature="tender_ingestion",
        )
    except Exception as exc:
        logger.warning("Gemini extraction failed for %s: %s", pdf_url, exc)
        return 0, 0, 1

    tenders = result.get("tenders") or []
    inserted = 0
    updated = 0
    errors = 0

    # PDFs stay online long after a tender closes (the one tender in prod
    # closed 5 months before it was scraped). Mirror the 30-day stale guard
    # the admin inline-HTML path already applies.
    stale_cutoff = (
        (datetime.now(timezone.utc) - timedelta(days=STALE_CLOSED_DAYS)).date().isoformat()
    )

    for raw_tender in tenders:
        # Map Gemini's schema output back to the "Tenders CSV" format so we can
        # reuse `tender_row_to_upsert` for normalization, date parsing, and dedup prep.
        csv_row = {
            "Procuring Entity": raw_tender.get("Procuring Entity", ""),
            "Reference Number": raw_tender.get("Reference Number", ""),
            "Title": raw_tender.get("Title", ""),
            "Category": raw_tender.get("Category", ""),
            "Description": raw_tender.get("Description", ""),
            "Closing Date": raw_tender.get("Closing Date", ""),
            "Province": raw_tender.get("Province", "National"),
            "Document URLs": public_url,  # The mirrored URL
            "Source URL": pdf_url,        # The original URL
            # Automatically flag as unverified for manual admin review
            "Authenticity Status": "unverified",
        }

        try:
            payload = tender_row_to_upsert(csv_row)
            if payload["closing_date"] < stale_cutoff:
                logger.info(
                    "Skipping stale tender (closed %s): %r",
                    payload["closing_date"],
                    payload["title"],
                )
                continue
            res, tender_id = await run_in_threadpool(
                _upsert_ingested_tender, supabase, payload
            )
            if res == "inserted":
                inserted += 1
            else:
                updated += 1
            # Matching JOINs tender_embeddings — without this, ingested
            # tenders never surface in /tenders/matches. Best-effort.
            await ensure_tender_embedding(supabase, tender_id, payload)
        except Exception as exc:
            logger.warning("Failed to upsert extracted tender %r: %s", csv_row.get("Title"), exc)
            errors += 1

    return inserted, updated, errors


async def ingest_tenders_pipeline(supabase: Client, source_slug: str | None = None, run_id: str | None = None) -> dict[str, Any]:
    """Main orchestration pipeline for scraping tender PDFs and extracting structured data.
    
    If source_slug is provided, only targets that source. Otherwise targets all active sources
    with a populated tender_url.
    """
    def _get_sources() -> list[dict]:
        query = supabase.table("procurement_sources").select("*").eq("is_active", True).not_.is_("tender_url", "null")
        if source_slug:
            query = query.eq("slug", source_slug)
        res = query.execute()
        return res.data or []
        
    sources = await run_in_threadpool(_get_sources)

    if run_id:
        try:
            def _insert_run():
                supabase.table("tender_ingestion_runs").upsert({
                    "id": run_id,
                    "status": "running",
                    "sources_queued": len(sources)
                }).execute()
            await run_in_threadpool(_insert_run)
        except Exception as e:
            logger.error("Failed to insert run %s: %s", run_id, e)

    results = []
    total_inserted = 0
    total_updated = 0
    errors_count = 0

    try:
        for source in sources:
            url = source["tender_url"]
            slug = source["slug"]

            if run_id:
                try:
                    def _heartbeat():
                        supabase.table("tender_ingestion_runs").update({
                            "heartbeat_at": datetime.now(timezone.utc).isoformat(),
                        }).eq("id", run_id).execute()
                    await run_in_threadpool(_heartbeat)
                except Exception as e:
                    logger.warning("run-status update failed: %s", e)

            pdf_links, fetch_error = await fetch_pdf_links(url)
            if fetch_error:
                logger.error("Source %s fetch failed: %s", slug, fetch_error)
                errors_count += 1

            source_inserted = 0
            source_updated = 0
            source_errors = 1 if fetch_error else 0

            for link in pdf_links:
                try:
                    inserted, updated, pdf_errors = await process_pdf(link, slug, supabase)
                    source_inserted += inserted
                    source_updated += updated
                    source_errors += pdf_errors
                    errors_count += pdf_errors
                except Exception as e:
                    logger.error("Pipeline process_pdf failed for %s: %s", link, e)
                    source_errors += 1
                    errors_count += 1

            total_inserted += source_inserted
            total_updated += source_updated
            
            if run_id:
                try:
                    def _update_run():
                        supabase.table("tender_ingestion_runs").update({
                            "tenders_inserted": total_inserted,
                            "tenders_updated": total_updated,
                            "errors_count": errors_count
                        }).eq("id", run_id).execute()
                    await run_in_threadpool(_update_run)
                except Exception as e:
                    logger.warning("run-status update failed: %s", e)

            results.append({
                "source": slug,
                "pdf_links_found": len(pdf_links),
                "inserted": source_inserted,
                "updated": source_updated,
                "errors": source_errors,
                "fetch_error": fetch_error,
            })
            
            # Rate limit between sources
            await asyncio.sleep(1)

        if run_id:
            try:
                def _complete_run():
                    supabase.table("tender_ingestion_runs").update({
                        "status": "complete",
                        "finished_at": datetime.now(timezone.utc).isoformat()
                    }).eq("id", run_id).execute()
                await run_in_threadpool(_complete_run)
            except Exception as e:
                logger.warning("run-status update failed: %s", e)

    except Exception as exc:
        if run_id:
            try:
                def _fail_run():
                    supabase.table("tender_ingestion_runs").update({
                        "status": "failed",
                        "finished_at": datetime.now(timezone.utc).isoformat()
                    }).eq("id", run_id).execute()
                await run_in_threadpool(_fail_run)
            except Exception as e:
                logger.warning("run-status update failed: %s", e)
        raise exc

    return {
        "sources_processed": len(sources),
        "total_inserted": total_inserted,
        "total_updated": total_updated,
        "errors_count": errors_count,
        "results": results
    }


def cleanup_zombie_tender_ingestion_runs(supabase: Client, *, stale_minutes: int = 15) -> None:
    """Mark stale 'running' ingestion runs as failed (e.g. after container restart).

    Two zombie shapes are cleaned:
    - runs whose last heartbeat is older than the cutoff, and
    - runs that never heartbeated (``heartbeat_at IS NULL``) but were started
      before the cutoff — a run killed during its first source dies before the
      first heartbeat write, and ``heartbeat_at < cutoff`` never matches NULL,
      so without this it would stay 'running' forever.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)).isoformat()
    supabase.table("tender_ingestion_runs").update({
        "status": "failed",
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }).eq("status", "running").or_(
        f"heartbeat_at.lt.{cutoff},and(heartbeat_at.is.null,started_at.lt.{cutoff})"
    ).execute()
