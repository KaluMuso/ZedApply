"""Tests for tender_embeddings.ensure_tender_embedding (matching backfill)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.tender_embeddings import (
    build_tender_embed_text,
    ensure_tender_embedding,
)

_TENDER = {
    "title": "Supply of Solar Panels",
    "procuring_entity": "Rural Electrification Authority",
    "category": "Goods",
    "province": "Eastern",
    "description": "400W panels for rural clinics.",
    "requirements": "ZABS certification.",
}


def _chainable_query(execute_results: list) -> MagicMock:
    query = MagicMock()
    for m in ("select", "eq", "limit", "insert"):
        getattr(query, m).return_value = query
    query.execute.side_effect = execute_results
    return query


def test_build_embed_text_mirrors_ingest_shape():
    text = build_tender_embed_text(_TENDER)
    assert text.startswith("Tender: Supply of Solar Panels\n")
    assert "Procuring Entity: Rural Electrification Authority" in text
    assert "Requirements: ZABS certification." in text


@pytest.mark.asyncio
async def test_skips_generation_when_embedding_exists():
    existing = MagicMock()
    existing.data = [{"id": "emb-1"}]
    supabase = MagicMock()
    supabase.table.return_value = _chainable_query([existing])

    with patch(
        "app.services.tender_embeddings.generate_embedding",
        new_callable=AsyncMock,
    ) as mock_embed:
        ok = await ensure_tender_embedding(supabase, "tid-1", _TENDER)

    assert ok is True
    mock_embed.assert_not_awaited()


@pytest.mark.asyncio
async def test_inserts_embedding_when_missing():
    no_existing = MagicMock()
    no_existing.data = []
    inserted = MagicMock()
    inserted.data = [{"id": "emb-new"}]
    supabase = MagicMock()
    query = _chainable_query([no_existing, inserted])
    supabase.table.return_value = query

    with patch(
        "app.services.tender_embeddings.generate_embedding",
        new_callable=AsyncMock,
        return_value=[0.1] * 768,
    ) as mock_embed:
        ok = await ensure_tender_embedding(supabase, "tid-1", _TENDER)

    assert ok is True
    mock_embed.assert_awaited_once()
    sent = query.insert.call_args[0][0]
    assert sent["tender_id"] == "tid-1"
    assert sent["embedding"] == [0.1] * 768
    assert "Supply of Solar Panels" in sent["content_chunk"]


@pytest.mark.asyncio
async def test_never_raises_on_embedding_failure():
    """Ingestion must not fail because the embedding provider is down."""
    no_existing = MagicMock()
    no_existing.data = []
    supabase = MagicMock()
    supabase.table.return_value = _chainable_query([no_existing])

    with patch(
        "app.services.tender_embeddings.generate_embedding",
        new_callable=AsyncMock,
        side_effect=ValueError("Embedding service is not configured."),
    ):
        ok = await ensure_tender_embedding(supabase, "tid-1", _TENDER)

    assert ok is False
