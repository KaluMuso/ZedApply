"""Central WhatsApp pacing: min gap, per-day cap, OTP bypass, drain behaviour."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.core.config import Settings
from app.services.notification_queue import pacing
from app.services.notification_queue.pacing import (
    SendBudget,
    check_pacing,
    is_pacing_bypass,
    next_cap_reset,
)
from tests._comms_fakes import DB

NOW = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)  # 12:00 Lusaka


def _cfg(**kw):
    base = dict(supabase_url="x", supabase_key="x", gemini_api_key="x", jwt_secret="x",
                whatsapp_send_min_gap_seconds=20, whatsapp_daily_send_cap=200)
    base.update(kw)
    return Settings(**base)


def _row(mt="referral_broadcast", channel="whatsapp_1to1"):
    return {"id": "q1", "channel": channel, "message_type": mt}


def _db(count=0, last=None):
    rows = [{"sent_at": last.isoformat()}] if last else []
    return DB({"notification_queue": rows}, counts={"notification_queue": count})


@pytest.mark.asyncio
async def test_min_gap_defers_until_gap_elapsed():
    db = _db(5, NOW - timedelta(seconds=5))
    d = await check_pacing(db, _row(), _cfg(), now=NOW)
    assert not d.allowed and d.reason == "min_gap"
    assert 14 < d.wait_seconds <= 15
    later = await check_pacing(db, _row(), _cfg(), now=NOW + timedelta(seconds=16))
    assert later.allowed


@pytest.mark.asyncio
async def test_in_process_reservation_spaces_back_to_back_sends():
    db = _db(0)
    assert (await check_pacing(db, _row(), _cfg(), now=NOW)).allowed
    second = await check_pacing(db, _row(), _cfg(), now=NOW + timedelta(seconds=1))
    assert not second.allowed and second.reason == "min_gap"


@pytest.mark.asyncio
async def test_daily_cap_blocks_marketing_and_defers_to_next_morning():
    d = await check_pacing(_db(200), _row(), _cfg(), now=NOW)
    assert not d.allowed and d.reason == "daily_cap"
    assert d.retry_at == next_cap_reset(NOW, _cfg())
    # next 07:00 Lusaka = 05:00 UTC tomorrow
    assert d.retry_at == datetime(2026, 11, 30, 5, 0, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_otp_bypasses_gap_and_cap_but_delays_following_sends():
    db = _db(500, NOW - timedelta(seconds=1))
    assert (await check_pacing(db, _row("otp"), _cfg(), now=NOW)).allowed
    after = await check_pacing(_db(0), _row(), _cfg(), now=NOW + timedelta(seconds=2))
    assert not after.allowed  # OTP reserved the gap


@pytest.mark.asyncio
async def test_non_1to1_channels_are_never_paced():
    d = await check_pacing(_db(999), _row(channel="whatsapp_channel"), _cfg(), now=NOW)
    assert d.allowed


@pytest.mark.asyncio
async def test_zero_disables_limits():
    cfg = _cfg(whatsapp_send_min_gap_seconds=0, whatsapp_daily_send_cap=0)
    assert (await check_pacing(_db(999, NOW), _row(), cfg, now=NOW)).allowed


def test_bypass_types():
    assert is_pacing_bypass("otp") and is_pacing_bypass("webhook_menu")
    assert is_pacing_bypass("unsubscribe_ack")
    assert not is_pacing_bypass("referral_broadcast")
    assert not is_pacing_bypass("match_digest")


@pytest.mark.asyncio
async def test_send_budget_counts_down():
    with patch.object(pacing, "sent_today", new=AsyncMock(return_value=(198, None))):
        b = await SendBudget.create(DB(), _cfg())
    assert b.take() and b.take() and not b.take() and b.exhausted


@pytest.mark.asyncio
async def test_dispatch_returns_paced_without_sending_or_claiming():
    from app.services.notification_queue import processor as proc

    row = {"id": "q1", "status": "pending", "channel": "whatsapp_1to1", "destination": "d",
           "body": "b", "message_type": "match_digest", "attempt_count": 0, "max_attempts": 7}
    db = DB({"notification_queue": [row]})
    decision = pacing.PacingDecision(False, "min_gap", NOW + timedelta(seconds=9), 9.0)
    with patch.object(proc, "check_session_ready", new=AsyncMock(return_value=(True, ""))), \
         patch.object(proc, "check_pacing", new=AsyncMock(return_value=decision)), \
         patch.object(proc, "waha_send_text", new=AsyncMock()) as send:
        out = await proc.dispatch_queue_item(db, "q1")
    assert out["status"] == "paced" and out["wait_seconds"] == 9.0
    send.assert_not_called()
    assert db.written("notification_queue", "update")[0]["last_error"] == "paced:min_gap"
    assert "status" not in db.written("notification_queue", "update")[0]


@pytest.mark.asyncio
async def test_drain_sleeps_out_short_gap_within_budget():
    from app.services.notification_queue import processor as proc

    db = DB({"notification_queue": [{"id": "q1"}]})
    calls = [{"status": "paced", "wait_seconds": 3}, {"status": "sent"}]
    with patch.object(proc, "dispatch_queue_item", new=AsyncMock(side_effect=calls)) as d, \
         patch.object(proc.asyncio, "sleep", new=AsyncMock()) as sl:
        counts = await proc.process_pending_notifications(db, limit=5)
    assert d.await_count == 2 and sl.await_count == 1 and counts["sent"] == 1


@pytest.mark.asyncio
async def test_drain_leaves_long_wait_for_next_tick():
    from app.services.notification_queue import processor as proc

    db = DB({"notification_queue": [{"id": "q1"}]})
    with patch.object(proc, "dispatch_queue_item",
                      new=AsyncMock(return_value={"status": "paced", "wait_seconds": 600})) as d, \
         patch.object(proc.asyncio, "sleep", new=AsyncMock()) as sl:
        counts = await proc.process_pending_notifications(db, limit=5)
    assert d.await_count == 1 and sl.await_count == 0 and counts["errors"] == 0
