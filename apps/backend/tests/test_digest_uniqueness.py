"""Digest matches must be unique jobs, and one digest per user per day."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import daily_digest as dd


@pytest.mark.asyncio
async def test_select_dedups_duplicate_rpc_rows_within_a_digest():
    # The matching RPC returns job-A twice; the digest must list it once.
    rpc_rows = [
        {"job_id": "A", "final_score": 90},
        {"job_id": "A", "final_score": 90},
        {"job_id": "B", "final_score": 80},
        {"job_id": "C", "final_score": 70},
    ]
    with (
        patch.object(dd, "run_matching_for_user", new_callable=AsyncMock, return_value=rpc_rows),
        patch.object(dd, "_fetch_sent_job_ids", new_callable=AsyncMock, return_value=set()),
        patch.object(dd, "_attach_job_labels", side_effect=lambda sel, sb: sel),
    ):
        out = await dd._select_digest_matches("u1", MagicMock(), min_score=10, top_n=3)
    ids = [r["job_id"] for r in out]
    assert ids == ["A", "B", "C"]  # A not repeated
    assert len(ids) == len(set(ids))


@pytest.mark.asyncio
async def test_select_skips_already_sent_and_dedups_together():
    rpc_rows = [{"job_id": "A"}, {"job_id": "B"}, {"job_id": "B"}, {"job_id": "C"}]
    with (
        patch.object(dd, "run_matching_for_user", new_callable=AsyncMock, return_value=rpc_rows),
        patch.object(dd, "_fetch_sent_job_ids", new_callable=AsyncMock, return_value={"A"}),
        patch.object(dd, "_attach_job_labels", side_effect=lambda sel, sb: sel),
    ):
        out = await dd._select_digest_matches("u1", MagicMock(), min_score=10, top_n=3)
    assert [r["job_id"] for r in out] == ["B", "C"]  # A sent, B not doubled


@pytest.mark.asyncio
async def test_sent_digest_today_true_when_row_exists():
    supabase = MagicMock()
    res = MagicMock(); res.data = [{"job_id": "x"}]
    (
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value
        .gte.return_value.limit.return_value.execute.return_value
    ) = res
    now = datetime(2026, 7, 10, 6, 0, tzinfo=timezone.utc)
    assert await dd._sent_digest_today("u1", supabase, dd.WHATSAPP_DAILY_DIGEST_CHANNEL, now) is True


@pytest.mark.asyncio
async def test_sent_digest_today_false_when_empty():
    supabase = MagicMock()
    res = MagicMock(); res.data = []
    (
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value
        .gte.return_value.limit.return_value.execute.return_value
    ) = res
    now = datetime(2026, 7, 10, 6, 0, tzinfo=timezone.utc)
    assert await dd._sent_digest_today("u1", supabase, dd.WHATSAPP_DAILY_DIGEST_CHANNEL, now) is False
