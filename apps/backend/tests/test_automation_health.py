"""Tests for automation monitoring and digest eligibility fixes."""
from datetime import datetime
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest

from app.api.v1 import matches as matches_module
from tests.conftest import FakeSupabaseQuery

INGEST_HEADERS = {"INGEST_API_KEY": "test-ingest-key"}


class TestWeeklyDigestMondayCat:
    @pytest.mark.asyncio
    async def test_skips_non_monday_in_lusaka(self, fake_supabase):
        from app.services.daily_digest import _eligible_weekly_users

        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(
                data=[{"id": "u1", "alert_frequency": "weekly", "email": "a@b.com"}]
            ),
        )
        sunday_cat = datetime(2026, 6, 21, 8, 0, tzinfo=ZoneInfo("Africa/Lusaka"))
        with patch("app.services.daily_digest.datetime") as mock_dt:
            mock_dt.now.return_value = sunday_cat
            users = await _eligible_weekly_users(fake_supabase)
        assert users == []

    @pytest.mark.asyncio
    async def test_includes_users_on_monday_lusaka(self, fake_supabase):
        from app.services.daily_digest import _eligible_weekly_users

        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(
                data=[{"id": "u1", "alert_frequency": "weekly", "email": "a@b.com"}]
            ),
        )
        monday_cat = datetime(2026, 6, 22, 8, 0, tzinfo=ZoneInfo("Africa/Lusaka"))
        with patch("app.services.daily_digest.datetime") as mock_dt:
            mock_dt.now.return_value = monday_cat
            users = await _eligible_weekly_users(fake_supabase)
        assert len(users) == 1


class TestMutedAutoMatchDigest:
    @pytest.mark.asyncio
    async def test_send_due_digest_skips_muted_users(self, fake_supabase):
        now = datetime(2026, 6, 24, 12, 0, tzinfo=ZoneInfo("UTC"))
        user = {
            "id": "u-muted",
            "alert_frequency": "muted",
            "last_notification_at": None,
            "preferred_notification_channel": "both",
            "subscription_tier": "starter",
            "whatsapp_verified": True,
            "whatsapp_number": "+260971234567",
            "email": "a@b.com",
        }
        sent = await matches_module._send_due_digest(user, fake_supabase, now)
        assert sent is False


class TestAutomationStatusEndpoint:
    def test_requires_api_key(self, client):
        resp = client.get("/api/v1/admin/automation/status")
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_returns_catalog_and_health(self, client, fake_supabase):
        fake_supabase.set_table(
            "user_notifications",
            FakeSupabaseQuery(data=[]),
        )
        fake_supabase.set_table(
            "match_batch_runs",
            FakeSupabaseQuery(data=[]),
        )
        with patch(
            "app.api.v1.health.check_waha_health",
            new_callable=AsyncMock,
            return_value=True,
        ):
            resp = client.get(
                "/api/v1/admin/automation/status",
                headers=INGEST_HEADERS,
            )
        assert resp.status_code == 200
        body = resp.json()
        assert "automations" in body
        assert len(body["automations"]) >= 5
        assert "delivery_stats" in body
        assert "channel_health" in body
