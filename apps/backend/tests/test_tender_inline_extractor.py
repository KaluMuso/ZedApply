"""Inline-HTML tender extraction: the path that unblocked HTML-listing sources.

Nearly all procurement sources list tenders as HTML rows, not linked PDFs, so
these tests pin: (1) the province default that stopped rows being silently
dropped, (2) the category default that avoids the NOT-NULL 23502, (3) the
stale/missing-date gates, and (4) moderation-preserving upsert.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import tender_inline_extractor as tie


def _future(days: int = 30) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).date().isoformat()


@pytest.mark.asyncio
async def test_defaults_province_and_category_then_upserts():
    """A listing row with no province/category must still ingest — the DB
    accepts 'National'/'General', and the old code wrongly dropped it."""
    supabase = MagicMock()
    extracted = [{"title": "Supply of Desks", "closing_date": _future()}]  # no province/category
    with (
        patch.object(tie, "extract_tenders_via_llm", new_callable=AsyncMock, return_value=extracted),
        patch.object(tie, "upsert_ingested_tender", new_callable=AsyncMock, return_value=("inserted", "tid-1")) as mock_up,
        patch.object(tie, "ensure_tender_embedding", new_callable=AsyncMock) as mock_embed,
    ):
        inserted, updated, errors = await tie.extract_inline_tenders(
            supabase, "<html>Desks</html>", "https://x.gov.zm/tenders", "Ministry of Education"
        )
    assert (inserted, updated) == (1, 0)
    assert errors == []
    sent = mock_up.await_args.args[1]
    assert sent["province"] == "National"
    assert sent["category"] == "General"
    assert sent["procuring_entity"] == "Ministry of Education"
    assert sent["authenticity_status"] == "unverified"
    mock_embed.assert_awaited_once()
    assert mock_embed.await_args.args[1] == "tid-1"


@pytest.mark.asyncio
async def test_skips_missing_and_stale_dates():
    supabase = MagicMock()
    extracted = [
        {"title": "No date tender"},  # missing closing_date -> skip
        {"title": "Old tender", "closing_date": "2020-01-01"},  # stale -> skip
        {"title": "Bad date", "closing_date": "not-a-date"},  # unparseable -> skip
        {"title": "Good tender", "closing_date": _future()},  # ingested
    ]
    with (
        patch.object(tie, "extract_tenders_via_llm", new_callable=AsyncMock, return_value=extracted),
        patch.object(tie, "upsert_ingested_tender", new_callable=AsyncMock, return_value=("inserted", "tid-9")),
        patch.object(tie, "ensure_tender_embedding", new_callable=AsyncMock),
    ):
        inserted, updated, errors = await tie.extract_inline_tenders(
            supabase, "<p>Tender listings for the quarter</p>", "https://x.gov.zm", "ZPPA"
        )
    assert inserted == 1
    assert len(errors) == 3  # three distinct skip reasons recorded


@pytest.mark.asyncio
async def test_llm_failure_is_surfaced_not_raised():
    supabase = MagicMock()
    with patch.object(
        tie, "extract_tenders_via_llm", new_callable=AsyncMock, side_effect=RuntimeError("gemini down")
    ):
        inserted, updated, errors = await tie.extract_inline_tenders(
            supabase, "<p>Procurement notices page</p>", "https://x.gov.zm", "ZESCO"
        )
    assert (inserted, updated) == (0, 0)
    assert errors and "gemini down" in errors[0]


@pytest.mark.asyncio
async def test_empty_text_short_circuits():
    supabase = MagicMock()
    with patch.object(tie, "extract_tenders_via_llm", new_callable=AsyncMock) as mock_llm:
        result = await tie.extract_inline_tenders(supabase, "   ", "https://x", "X")
    assert result == (0, 0, [])
    mock_llm.assert_not_awaited()  # no point calling the LLM on an empty page


def test_upsert_preserve_moderation_strips_admin_fields_on_update():
    """Re-scrape of an existing tender must not reset admin moderation."""
    supabase = MagicMock()
    query = MagicMock()
    for m in ("select", "eq", "limit", "update", "insert"):
        getattr(query, m).return_value = query
    supabase.table.return_value = query
    existing = MagicMock(); existing.data = [{"id": "r1", "document_urls": []}]
    updated = MagicMock(); updated.data = [{"id": "r1"}]
    query.execute.side_effect = [existing, updated]

    payload = {
        "title": "T", "procuring_entity": "MoH", "reference_number": "R/1",
        "closing_date": "2026-09-01", "is_active": True,
        "authenticity_status": "unverified", "authenticity_notes": None,
        "procuring_entity_verified": False,
    }
    status, row_id = tie._upsert_ingested_tender_sync(supabase, payload, preserve_moderation=True)
    assert (status, row_id) == ("updated", "r1")
    sent = query.update.call_args[0][0]
    for f in tie._ADMIN_MODERATION_FIELDS:
        assert f not in sent


def test_strip_html_drops_scripts_and_tags():
    html = "<style>a{}</style><script>x()</script><p>Tender <b>ABC</b> closes soon</p>"
    assert tie.strip_html_to_text(html) == "Tender ABC closes soon"
