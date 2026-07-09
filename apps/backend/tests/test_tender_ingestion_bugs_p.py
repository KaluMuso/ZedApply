"""Regression tests for tender_ingestion.py bugs A/B/C (PR P)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.tender_ingestion import (
    _upsert_ingested_tender,
    cleanup_zombie_tender_ingestion_runs,
    ingest_tenders_pipeline,
    process_pdf,
)


class _TrackingQuery:
    """Minimal chainable query mock that records method calls."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple, dict]] = []

    def _record(self, name: str, *args, **kwargs):
        self.calls.append((name, args, kwargs))
        return self

    def select(self, *args, **kwargs):
        return self._record("select", *args, **kwargs)

    def insert(self, *args, **kwargs):
        return self._record("insert", *args, **kwargs)

    def update(self, *args, **kwargs):
        return self._record("update", *args, **kwargs)

    def upsert(self, *args, **kwargs):
        return self._record("upsert", *args, **kwargs)

    def eq(self, *args, **kwargs):
        return self._record("eq", *args, **kwargs)

    def lt(self, *args, **kwargs):
        return self._record("lt", *args, **kwargs)

    @property
    def not_(self):
        return self

    def is_(self, *args, **kwargs):
        return self._record("is_", *args, **kwargs)

    def execute(self):
        result = MagicMock()
        result.data = []
        return result


class _TrackingSupabase:
    def __init__(self, sources: list[dict] | None = None) -> None:
        self._sources = sources or []
        self.tables: dict[str, _TrackingQuery] = {}
        self.storage = MagicMock()
        bucket = MagicMock()
        bucket.upload = MagicMock()
        bucket.get_public_url = MagicMock(return_value="https://storage.example/tenders/x.pdf")
        self.storage.from_.return_value = bucket

    def table(self, name: str) -> _TrackingQuery:
        if name not in self.tables:
            self.tables[name] = _TrackingQuery()
        query = self.tables[name]

        if name == "procurement_sources":

            def _execute():
                result = MagicMock()
                result.data = self._sources
                return result

            query.execute = _execute  # type: ignore[method-assign]

        return query


@pytest.mark.asyncio
async def test_bug_a_storage_path_derived():
    """storage_path must be derived before upload — not a NameError."""
    pdf_bytes = b"%PDF-1.4 fake tender content"
    pdf_url = "https://example.com/docs/tender-notice.pdf"
    source_slug = "zppa"

    supabase = _TrackingSupabase()
    bucket = supabase.storage.from_.return_value

    with (
        patch(
            "app.services.tender_ingestion.download_pdf",
            new_callable=AsyncMock,
            return_value=pdf_bytes,
        ),
        patch("app.services.tender_ingestion.extract_text_from_pdf", return_value=""),
    ):
        inserted, updated, errors = await process_pdf(pdf_url, source_slug, supabase)  # type: ignore[arg-type]

    assert inserted == 0 and updated == 0
    assert errors == 1  # empty extraction counts as an error, not a silent zero
    bucket.upload.assert_called_once()
    storage_path = bucket.upload.call_args[0][0]
    pattern = re.compile(
        rf"^{re.escape(source_slug)}/[0-9a-f]{{16}}-tender-notice\.pdf$"
    )
    assert pattern.match(storage_path), f"unexpected storage_path: {storage_path!r}"


@pytest.mark.asyncio
async def test_bug_b_single_run_row():
    """Only one upsert to tender_ingestion_runs — no duplicate insert block."""
    run_id = "run-abc-123"
    supabase = _TrackingSupabase(sources=[])

    with patch(
        "app.services.tender_ingestion.run_in_threadpool",
        new_callable=AsyncMock,
        side_effect=lambda fn, *args, **kwargs: fn(*args, **kwargs),
    ):
        result = await ingest_tenders_pipeline(supabase, run_id=run_id)  # type: ignore[arg-type]

    assert result["sources_processed"] == 0
    runs_query = supabase.tables["tender_ingestion_runs"]
    upsert_calls = [c for c in runs_query.calls if c[0] == "upsert"]
    insert_calls = [c for c in runs_query.calls if c[0] == "insert"]
    assert len(upsert_calls) == 1
    assert insert_calls == []
    assert upsert_calls[0][1][0]["id"] == run_id
    assert upsert_calls[0][1][0]["status"] == "running"


@pytest.mark.asyncio
async def test_bug_c_heartbeat_written():
    """heartbeat_at is updated once per source iteration before fetch_pdf_links."""
    run_id = "run-heartbeat-1"
    sources = [
        {"slug": "zppa", "tender_url": "https://example.com/zppa"},
        {"slug": "ceec", "tender_url": "https://example.com/ceec"},
    ]
    supabase = _TrackingSupabase(sources=sources)

    with (
        patch(
            "app.services.tender_ingestion.fetch_source_html",
            new_callable=AsyncMock,
            return_value=("", None),
        ),
        patch(
            "app.services.tender_ingestion.run_in_threadpool",
            new_callable=AsyncMock,
            side_effect=lambda fn, *args, **kwargs: fn(*args, **kwargs),
        ),
        patch("app.services.tender_ingestion.asyncio.sleep", new_callable=AsyncMock),
    ):
        await ingest_tenders_pipeline(supabase, run_id=run_id)  # type: ignore[arg-type]

    runs_query = supabase.tables["tender_ingestion_runs"]
    heartbeat_updates = [
        call[1][0]
        for call in runs_query.calls
        if call[0] == "update" and "heartbeat_at" in call[1][0]
    ]
    assert len(heartbeat_updates) == len(sources)
    for payload in heartbeat_updates:
        datetime.fromisoformat(payload["heartbeat_at"].replace("Z", "+00:00"))


def _chainable_query():
    query = MagicMock()
    for m in ("select", "eq", "limit", "update", "insert"):
        getattr(query, m).return_value = query
    return query


def test_reingest_preserves_admin_moderation_fields():
    """Re-scraping an existing tender must not re-activate it or reset its
    authenticity verdict — admins deactivate fraudulent tenders and the daily
    pipeline sees the same PDF again the next night."""
    supabase = MagicMock()
    query = _chainable_query()
    supabase.table.return_value = query

    existing_row = MagicMock()
    existing_row.data = [{"id": "row-1", "document_urls": [{"name": "old", "url": "u1"}]}]
    update_result = MagicMock()
    update_result.data = [{"id": "row-1"}]
    query.execute.side_effect = [existing_row, update_result]

    payload = {
        "title": "Supply of X",
        "procuring_entity": "Ministry of Health",
        "reference_number": "MOH/2026/001",
        "closing_date": "2026-08-01",
        "document_urls": [{"name": "new", "url": "u2"}],
        "is_active": True,
        "authenticity_status": "unverified",
        "authenticity_notes": None,
        "procuring_entity_verified": False,
    }
    result, row_id = _upsert_ingested_tender(supabase, payload)

    assert result == "updated"
    assert row_id == "row-1"
    sent = query.update.call_args[0][0]
    for admin_field in (
        "is_active",
        "authenticity_status",
        "authenticity_notes",
        "procuring_entity_verified",
    ):
        assert admin_field not in sent, f"{admin_field} must not be overwritten on update"
    # Non-moderation fields still refresh, and document_urls merge
    assert sent["title"] == "Supply of X"
    assert sent["document_urls"] == [
        {"name": "old", "url": "u1"},
        {"name": "new", "url": "u2"},
    ]


def test_first_insert_keeps_moderation_defaults():
    """The INSERT path must still carry is_active/authenticity defaults."""
    supabase = MagicMock()
    query = _chainable_query()
    supabase.table.return_value = query

    no_existing = MagicMock()
    no_existing.data = []
    insert_result = MagicMock()
    insert_result.data = [{"id": "row-new"}]
    query.execute.side_effect = [no_existing, insert_result]

    payload = {
        "title": "Supply of Y",
        "procuring_entity": "ZESCO",
        "reference_number": None,
        "closing_date": "2026-09-01",
        "is_active": True,
        "authenticity_status": "unverified",
    }
    result, row_id = _upsert_ingested_tender(supabase, payload)

    assert result == "inserted"
    assert row_id == "row-new"
    sent = query.insert.call_args[0][0]
    assert sent["is_active"] is True
    assert sent["authenticity_status"] == "unverified"


@pytest.mark.asyncio
async def test_process_pdf_skips_stale_and_backfills_embedding():
    """Long-closed tenders (PDF still online) are skipped, and every
    upserted tender gets a tender_embeddings backfill so matching sees it."""
    future_close = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
    gemini_result = {
        "tenders": [
            {
                "Procuring Entity": "Ministry of Health",
                "Title": "Fresh tender",
                "Closing Date": future_close,
                "Province": "Lusaka",
            },
            {
                "Procuring Entity": "Ministry of Health",
                "Title": "Long closed tender",
                "Closing Date": "2020-01-01",
                "Province": "Lusaka",
            },
        ]
    }
    supabase = _TrackingSupabase()

    with (
        patch(
            "app.services.tender_ingestion.download_pdf",
            new_callable=AsyncMock,
            return_value=b"%PDF-1.4 fake",
        ),
        patch(
            "app.services.tender_ingestion.extract_text_from_pdf",
            return_value="tender text",
        ),
        patch(
            "app.services.tender_ingestion.generate_json",
            new_callable=AsyncMock,
            return_value=gemini_result,
        ),
        patch(
            "app.services.tender_ingestion._upsert_ingested_tender",
            return_value=("inserted", "tid-1"),
        ) as mock_upsert,
        patch(
            "app.services.tender_ingestion.ensure_tender_embedding",
            new_callable=AsyncMock,
        ) as mock_embed,
        patch(
            "app.services.tender_ingestion.run_in_threadpool",
            new_callable=AsyncMock,
            side_effect=lambda fn, *args, **kwargs: fn(*args, **kwargs),
        ),
    ):
        inserted, updated, errors = await process_pdf(
            "https://moh.gov.zm/tender.pdf", "moh", supabase  # type: ignore[arg-type]
        )

    assert (inserted, updated, errors) == (1, 0, 0)
    assert mock_upsert.call_count == 1
    upserted_payload = mock_upsert.call_args[0][1]
    assert upserted_payload["title"] == "Fresh tender"
    mock_embed.assert_awaited_once()
    assert mock_embed.await_args[0][1] == "tid-1"


def test_startup_cleanup():
    """Zombie cleanup marks stale running rows failed using a 15-minute cutoff.

    The filter must catch BOTH stale-heartbeat runs and never-heartbeated runs
    (``heartbeat_at IS NULL``) that started before the cutoff, so a run killed
    before its first heartbeat can't stay 'running' forever.
    """
    supabase = MagicMock()
    query = MagicMock()
    supabase.table.return_value = query
    query.update.return_value = query
    query.eq.return_value = query
    query.or_.return_value = query

    before = datetime.now(timezone.utc)
    cleanup_zombie_tender_ingestion_runs(supabase, stale_minutes=15)
    after = datetime.now(timezone.utc)

    supabase.table.assert_called_once_with("tender_ingestion_runs")
    query.update.assert_called_once()
    update_payload = query.update.call_args[0][0]
    assert update_payload["status"] == "failed"
    assert "finished_at" in update_payload

    query.eq.assert_called_once_with("status", "running")
    query.or_.assert_called_once()
    or_filter = query.or_.call_args[0][0]
    # both zombie shapes present in the OR filter
    assert "heartbeat_at.lt." in or_filter
    assert "and(heartbeat_at.is.null,started_at.lt." in or_filter

    # the cutoff timestamp embedded in the filter must be ~15 minutes old
    cutoff_str = or_filter.split("heartbeat_at.lt.")[1].split(",")[0]
    cutoff = datetime.fromisoformat(cutoff_str.replace("Z", "+00:00"))
    expected_min = before - timedelta(minutes=15, seconds=2)
    expected_max = after - timedelta(minutes=15)
    assert expected_min <= cutoff <= expected_max

    query.execute.assert_called_once()
