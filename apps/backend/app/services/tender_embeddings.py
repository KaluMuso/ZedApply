"""Ensure pgvector rows exist for ingested tenders.

The match_tenders RPC (migrations 122/136) INNER JOINs tender_embeddings, so a
tender without an embedding row can never appear in /tenders/matches. Only the
legacy POST /tenders/ingest endpoint wrote embeddings; the PDF pipeline, the
admin CSV import, and the daily scrape-source path all inserted bare tenders —
which is why prod had rows in `tenders` but 0 rows in `tender_embeddings`.

Best-effort by design: embedding failure must never fail an ingest, it just
leaves the tender out of semantic matching until the next run retries.
"""
from __future__ import annotations

import logging

from fastapi.concurrency import run_in_threadpool
from supabase import Client

from app.services.embedding import generate_embedding

logger = logging.getLogger(__name__)


def build_tender_embed_text(tender: dict) -> str:
    """Mirror the embed-text shape used by POST /tenders/ingest."""
    return (
        f"Tender: {tender.get('title') or ''}\n"
        f"Procuring Entity: {tender.get('procuring_entity') or ''}\n"
        f"Category: {tender.get('category') or ''}\n"
        f"Province: {tender.get('province') or ''}\n"
        f"Description: {tender.get('description') or ''}\n"
        f"Requirements: {tender.get('requirements') or ''}"
    )


async def ensure_tender_embedding(
    supabase: Client, tender_id: str, tender: dict
) -> bool:
    """Create a tender_embeddings row for tender_id if none exists yet.

    Returns True when an embedding exists after the call (pre-existing or
    newly created). Never raises — ingestion must not fail on embedding
    hiccups (quota, network); the next pipeline run retries the miss.
    """
    try:
        def _existing():
            return (
                supabase.table("tender_embeddings")
                .select("id")
                .eq("tender_id", tender_id)
                .limit(1)
                .execute()
            )

        res = await run_in_threadpool(_existing)
        if res.data:
            return True

        embed_text = build_tender_embed_text(tender)
        embedding = await generate_embedding(embed_text, supabase=supabase)

        def _insert():
            return (
                supabase.table("tender_embeddings")
                .insert(
                    {
                        "tender_id": tender_id,
                        "embedding": embedding,
                        "content_chunk": embed_text,
                    }
                )
                .execute()
            )

        ins = await run_in_threadpool(_insert)
        if not ins.data:
            logger.warning("tender_embeddings insert returned empty for %s", tender_id)
            return False
        return True
    except Exception as exc:
        logger.warning("ensure_tender_embedding failed for %s: %s", tender_id, exc)
        return False
