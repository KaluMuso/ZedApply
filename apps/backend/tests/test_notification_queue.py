"""Tests for central WhatsApp notification queue."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from app.services.notification_queue.constants import (
    MAX_QUEUE_ATTEMPTS,
    RETRY_DELAYS_SECONDS,
    STATUS_SENT,
)
from app.services.notification_queue.enqueue import enqueue_notification, phone_to_chat_id
from app.services.notification_queue.processor import (
    _next_retry_at,
    dispatch_queue_item,
    process_pending_notifications,
)
from app.services.notification_queue.receipts import ack_to_receipt_status, process_message_ack
from tests.conftest import FakeSupabaseQuery

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "supabase" / "migrations"


def test_153_notification_queue_migration():
    sql = (MIGRATIONS / "153_notification_queue.sql").read_text(encoding="utf-8")
    for table in (
        "notification_queue",
        "notification_attempts",
        "notification_receipts",
        "notification_dead_letters",
        "waha_health_snapshots",
    ):
        assert table in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql


def test_retry_schedule_matches_spec():
    assert RETRY_DELAYS_SECONDS == (60, 300, 900, 3600, 21600, 86400)
    assert MAX_QUEUE_ATTEMPTS == 7


def test_phone_to_chat_id():
    assert phone_to_chat_id("+260761359005") == "260761359005@c.us"


def test_ack_mapping():
    assert ack_to_receipt_status(2) == "delivered"
    assert ack_to_receipt_status(3) == "read"
    assert ack_to_receipt_status(99) is None


def test_next_retry_at_uses_exponential_schedule():
    first = _next_retry_at(1)
    second = _next_retry_at(2)
    assert (second - first).total_seconds() >= RETRY_DELAYS_SECONDS[0] - 1


@pytest.mark.asyncio
async def test_enqueue_inserts_pending_row(fake_supabase):
    fake_supabase.set_table(
        "notification_queue",
        FakeSupabaseQuery(data=[{"id": "q-1", "status": "pending"}]),
    )
    qid = await enqueue_notification(
        fake_supabase,
        phone="+260761359005",
        body="hello",
        message_type="test",
    )
    assert qid == "q-1"


@pytest.mark.asyncio
@patch(
    "app.services.notification_queue.processor.waha_send_text",
    new_callable=AsyncMock,
)
@patch(
    "app.services.whatsapp.ensure_session_started",
    new_callable=AsyncMock,
    return_value=True,
)
async def test_dispatch_marks_sent(_session, mock_send, fake_supabase):
    mock_send.return_value = {"id": "waha-msg-1"}
    row = {
        "id": "q-1",
        "status": "pending",
        "destination": "260761359005@c.us",
        "body": "hi",
        "channel": "whatsapp_1to1",
        "message_type": "test",
        "attempt_count": 0,
        "max_attempts": 7,
        "user_id": None,
        "metadata": {},
    }
    fake_supabase.set_table("notification_queue", FakeSupabaseQuery(data=[row]))
    fake_supabase.set_table("notification_attempts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("notification_receipts", FakeSupabaseQuery(data=[]))

    result = await dispatch_queue_item(fake_supabase, "q-1")
    assert result["status"] == "sent"
    assert result["waha_message_id"] == "waha-msg-1"
    mock_send.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_message_ack_records_receipt(fake_supabase):
    fake_supabase.set_table(
        "notification_queue",
        FakeSupabaseQuery(data=[{"id": "q-1", "user_id": "u-1"}]),
    )
    fake_supabase.set_table("notification_receipts", FakeSupabaseQuery(data=[]))
    out = await process_message_ack(fake_supabase, {"id": "waha-msg-1", "ack": 2})
    assert out["status"] == "recorded"
    assert out["receipt"] == "delivered"


@pytest.mark.asyncio
@patch(
    "app.services.notification_queue.processor.dispatch_queue_item",
    new_callable=AsyncMock,
)
async def test_process_pending_drains_due_items(mock_dispatch, fake_supabase):
    mock_dispatch.return_value = {"status": "sent"}
    fake_supabase.set_table(
        "notification_queue",
        FakeSupabaseQuery(data=[{"id": "q-1"}, {"id": "q-2"}]),
    )
    counts = await process_pending_notifications(fake_supabase, limit=10)
    assert counts["sent"] == 2
    assert mock_dispatch.await_count == 2


@pytest.mark.asyncio
@patch(
    "app.services.notification_queue.processor.waha_send_text",
    new_callable=AsyncMock,
)
@patch(
    "app.services.whatsapp.ensure_session_started",
    new_callable=AsyncMock,
    return_value=True,
)
async def test_dispatch_skips_in_flight_processing(_session, mock_send, fake_supabase):
    row = {
        "id": "q-1",
        "status": "processing",
        "destination": "260761359005@c.us",
        "body": "hi",
        "channel": "whatsapp_1to1",
        "message_type": "test",
        "attempt_count": 1,
        "max_attempts": 7,
        "user_id": None,
        "metadata": {},
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    fake_supabase.set_table("notification_queue", FakeSupabaseQuery(data=[row]))

    result = await dispatch_queue_item(fake_supabase, "q-1")
    assert result["status"] == "in_flight"
    mock_send.assert_not_awaited()
