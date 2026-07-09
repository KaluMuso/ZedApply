"""Shared inline-HTML tender extraction + upsert.

Most Zambian procurement sources list tenders as HTML rows/cards, not as
linked ``.pdf`` files. The per-source admin endpoint already handled that case
(strip tags -> LLM -> upsert), but the batch pipeline
(``tender_ingestion.ingest_tenders_pipeline``) did NOT — it only processed
linked PDFs and inserted 0 for every HTML-listing source (i.e. nearly all of
them). This module holds ONE inline-extraction path so both callers stay in
sync, and owns the canonical upsert so there is no import cycle between the
pipeline and the endpoint.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi.concurrency import run_in_threadpool
from supabase import Client

from app.services.tender_embeddings import ensure_tender_embedding
from app.services.tender_pdf_extractor import extract_tenders_via_llm
from app.services.zaqa import mentions_zaqa

logger = logging.getLogger(__name__)

# Extracted tenders whose closing date is older than this many days are
# skipped — listing pages keep historical/awarded notices online for months.
STALE_CLOSED_DAYS = 30

# Admin-owned moderation fields that an automated re-scrape must never
# overwrite: a tender an admin deactivated or flagged fraudulent must not be
# republished as active/unverified just because the source page still lists it.
_ADMIN_MODERATION_FIELDS = (
    "is_active",
    "authenticity_status",
    "authenticity_notes",
    "procuring_entity_verified",
)


def _upsert_ingested_tender_sync(
    supabase: Client, payload: dict, *, preserve_moderation: bool = True
) -> tuple[str, str]:
    """Upsert by reference_number, else (procuring_entity, title, closing_date).

    Returns ("inserted" | "updated", tender_id) so callers can backfill the
    tender_embeddings row that matching depends on. ``preserve_moderation``
    strips admin-owned moderation fields from UPDATEs (never from INSERTs, so
    first-seen tenders still carry their defaults).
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

        # Merge document_urls to prevent data loss.
        existing_urls = existing.data[0].get("document_urls") or []
        new_urls = payload.get("document_urls") or []
        merged_urls = []
        for u in existing_urls + new_urls:
            if u not in merged_urls:
                merged_urls.append(u)
        payload["document_urls"] = merged_urls

        if preserve_moderation:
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


async def upsert_ingested_tender(
    supabase: Client, payload: dict, *, preserve_moderation: bool = True
) -> tuple[str, str]:
    return await run_in_threadpool(
        _upsert_ingested_tender_sync, supabase, payload,
        preserve_moderation=preserve_moderation,
    )


def strip_html_to_text(html: str) -> str:
    """Reduce raw HTML to visible text the LLM can read (drop script/style)."""
    text = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<script[^>]*>.*?</script>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


async def extract_inline_tenders(
    supabase: Client,
    html: str,
    tender_url: str,
    source_name: str,
    *,
    preserve_moderation: bool = True,
) -> tuple[int, int, list[str]]:
    """Extract tenders directly from a listing page's HTML text and upsert them.

    Returns (inserted, updated, errors). Used when a source exposes no linked
    PDFs. Defaults the two NOT-NULL-without-safe-default columns the LLM often
    omits for terse listing rows — ``category`` (no DB default -> a null 23502'd
    the whole insert, Sentry ZEDCV-BACKEND-4B) and ``province`` (the old code
    silently *dropped* rows the DB would have accepted at its 'National'
    default). Rows still need a title and a parseable, non-stale closing date.
    """
    text = strip_html_to_text(html)
    if not text:
        return 0, 0, []

    try:
        extracted = await extract_tenders_via_llm(text, tender_url)
    except Exception as exc:
        logger.error("inline tender extraction failed for %s: %s", tender_url, exc)
        return 0, 0, [f"Failed to extract inline tenders: {exc}"]

    inserted = 0
    updated = 0
    errors: list[str] = []
    stale_cutoff = datetime.now(timezone.utc) - timedelta(days=STALE_CLOSED_DAYS)

    for tender in extracted:
        tender["procuring_entity"] = source_name
        tender["source_url"] = tender_url
        tender["authenticity_status"] = "unverified"
        if not tender.get("category"):
            tender["category"] = "General"
        if not tender.get("province"):
            tender["province"] = "National"
        tender["requires_zaqa"] = bool(tender.get("requires_zaqa")) or mentions_zaqa(
            tender.get("title"), tender.get("description"),
            tender.get("requirements"), tender.get("eligibility_criteria"),
        )

        if not tender.get("title") or not tender.get("closing_date"):
            errors.append(f"Skipped missing required fields: {tender.get('title')}")
            continue

        try:
            closing = datetime.fromisoformat(
                str(tender["closing_date"]).replace("Z", "+00:00")
            )
            if closing.tzinfo is None:
                closing = closing.replace(tzinfo=timezone.utc)
        except ValueError:
            errors.append(f"Skipped unparseable closing_date: {tender.get('title')}")
            continue
        if closing < stale_cutoff:
            errors.append(
                f"Skipped stale tender (closed {closing.date()}): {tender.get('title')}"
            )
            continue

        try:
            status, row_id = await upsert_ingested_tender(
                supabase, tender, preserve_moderation=preserve_moderation
            )
            if status == "inserted":
                inserted += 1
            else:
                updated += 1
            # match_tenders JOINs tender_embeddings — backfill so this tender
            # can surface in /tenders/matches. Best-effort.
            await ensure_tender_embedding(supabase, row_id, tender)
        except Exception as exc:
            logger.error("inline tender upsert failed %r: %s", tender.get("title"), exc)
            errors.append(f"DB error for {tender.get('title')}: {exc}")

    return inserted, updated, errors
