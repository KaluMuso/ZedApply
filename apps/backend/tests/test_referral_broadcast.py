"""Tests for referral broadcast gating and operator alert endpoint."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services.referral_broadcast import run_weekly_referral_broadcast
from tests.conftest import FakeSupabaseQuery

INGEST_HEADERS = {"INGEST_API_KEY": "test-ingest-key"}


@pytest.mark.asyncio
@patch("app.services.referral_broadcast.send_whatsapp_message", new_callable=AsyncMock)
async def test_referral_skips_free_tier(mock_send, fake_supabase):
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "u-free",
                    "phone": "+260761359005",
                    "whatsapp_number": "+260761359005",
                    "whatsapp_verified": True,
                    "full_name": "Free User",
                    "referral_code": "REF123",
                    "preferred_notification_channel": "whatsapp",
                    "subscription_tier": "free",
                    "quiet_hours_start": "20:00",
                    "quiet_hours_end": "07:00",
                    "display_timezone": "Africa/Lusaka",
                }
            ]
        ),
    )
    fake_supabase.set_table("referral_events", FakeSupabaseQuery(data=[], count=0))
    fake_supabase.set_table("referral_clicks", FakeSupabaseQuery(data=[], count=0))

    result = await run_weekly_referral_broadcast(fake_supabase)
    assert result["sent"] == 0
    assert result["skipped"] == 1
    mock_send.assert_not_called()


@pytest.mark.asyncio
@patch("app.services.referral_broadcast.user_in_quiet_hours", return_value=False)
@patch("app.services.referral_broadcast.send_whatsapp_message", new_callable=AsyncMock)
async def test_referral_queues_paid_whatsapp_user(mock_send, _quiet, fake_supabase):
    mock_send.return_value = {"queued": True, "queue_id": "q-1"}
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "u-paid",
                    "phone": "+260761359006",
                    "whatsapp_number": "+260761359006",
                    "whatsapp_verified": True,
                    "full_name": "Paid User",
                    "referral_code": "REF456",
                    "preferred_notification_channel": "whatsapp",
                    "subscription_tier": "starter",
                    "quiet_hours_start": "20:00",
                    "quiet_hours_end": "07:00",
                    "display_timezone": "Africa/Lusaka",
                }
            ]
        ),
    )
    fake_supabase.set_table("referral_events", FakeSupabaseQuery(data=[], count=0))
    fake_supabase.set_table("referral_clicks", FakeSupabaseQuery(data=[], count=0))

    result = await run_weekly_referral_broadcast(fake_supabase)
    assert result["sent"] == 1
    mock_send.assert_awaited_once()
    kwargs = mock_send.await_args.kwargs
    assert kwargs.get("wait") is False
    assert kwargs.get("message_type") == "referral_weekly"


class TestOperatorAlertEndpoint:
    @patch("app.api.v1.admin_whatsapp.queue_operator_alert", new_callable=AsyncMock)
    def test_operator_alert_queues_message(self, mock_queue, client):
        mock_queue.return_value = {"queued": True, "queue_id": "q-op-1"}
        resp = client.post(
            "/api/v1/admin/whatsapp/operator-alert",
            headers=INGEST_HEADERS,
            json={"text": "Test alert", "message_type": "sentry_alert", "wait": False},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "queued"
        assert body["queue_id"] == "q-op-1"
        mock_queue.assert_awaited_once()

    def test_operator_alert_rejects_missing_key(self, client):
        resp = client.post(
            "/api/v1/admin/whatsapp/operator-alert",
            json={"text": "nope"},
        )
        assert resp.status_code == 401
