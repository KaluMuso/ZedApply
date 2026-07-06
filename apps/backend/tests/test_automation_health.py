"""Tests for automation monitoring and digest eligibility fixes."""
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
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

    def test_admin_jwt_is_accepted(self, client, fake_supabase, admin_headers):
        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(data=[{"id": "admin-user-id", "role": "admin"}]),
        )
        fake_supabase.set_table("user_notifications", FakeSupabaseQuery(data=[]))
        fake_supabase.set_table("match_batch_runs", FakeSupabaseQuery(data=[]))
        with patch(
            "app.api.v1.health.check_waha_health",
            new_callable=AsyncMock,
            return_value=True,
        ), patch(
            "app.services.automation_health.check_waha_health",
            new_callable=AsyncMock,
            return_value=True,
        ), patch(
            "app.services.automation_health._check_n8n",
            new_callable=AsyncMock,
            return_value={"ok": True, "latency_ms": 9},
        ):
            resp = client.get("/api/v1/admin/automation/status", headers=admin_headers)
        assert resp.status_code == 200
        assert resp.json()["services"]["n8n"]["ok"] is True

    def test_non_admin_jwt_is_rejected(self, client, fake_supabase, auth_headers):
        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(data=[{"id": "test-user-id", "role": "user"}]),
        )
        resp = client.get("/api/v1/admin/automation/status", headers=auth_headers)
        assert resp.status_code == 403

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
        ), patch(
            "app.services.automation_health.check_waha_health",
            new_callable=AsyncMock,
            return_value=True,
        ), patch(
            "app.services.automation_health._check_n8n",
            new_callable=AsyncMock,
            return_value={"ok": True, "latency_ms": 12},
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
        assert set(body["services"]) == {"n8n", "waha", "supabase"}


class TestCoreServicesBlock:
    @pytest.mark.asyncio
    async def test_all_services_healthy(self, fake_supabase):
        from app.core.config import get_settings
        from app.services.automation_health import check_core_services

        n8n_resp = MagicMock(status_code=200)
        http_client = MagicMock()
        http_client.get = AsyncMock(return_value=n8n_resp)
        with patch(
            "app.services.automation_health.httpx.AsyncClient"
        ) as client_cls, patch(
            "app.services.automation_health.check_waha_health",
            new_callable=AsyncMock,
            return_value=True,
        ):
            client_cls.return_value.__aenter__ = AsyncMock(return_value=http_client)
            client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            services = await check_core_services(fake_supabase, get_settings())

        assert services["n8n"] == {
            "ok": True,
            "latency_ms": services["n8n"]["latency_ms"],
        }
        assert isinstance(services["n8n"]["latency_ms"], int)
        assert services["waha"]["ok"] is True
        assert isinstance(services["waha"]["latency_ms"], int)
        assert services["supabase"]["ok"] is True
        http_client.get.assert_awaited_once_with(get_settings().n8n_health_url)

    @pytest.mark.asyncio
    async def test_failures_are_captured_not_raised(self, fake_supabase):
        import httpx as httpx_mod

        from app.core.config import get_settings
        from app.services.automation_health import check_core_services

        http_client = MagicMock()
        http_client.get = AsyncMock(
            side_effect=httpx_mod.ConnectError("connection refused")
        )
        with patch(
            "app.services.automation_health.httpx.AsyncClient"
        ) as client_cls, patch(
            "app.services.automation_health.check_waha_health",
            new_callable=AsyncMock,
            side_effect=Exception("waha down"),
        ):
            client_cls.return_value.__aenter__ = AsyncMock(return_value=http_client)
            client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            services = await check_core_services(fake_supabase, get_settings())

        assert services["n8n"]["ok"] is False
        assert "error" in services["n8n"]
        assert services["waha"]["ok"] is False
        assert services["waha"]["error"] == "waha down"
        # FakeSupabase still answers the trivial select.
        assert services["supabase"]["ok"] is True

    @pytest.mark.asyncio
    async def test_waha_not_working_reports_error(self, fake_supabase):
        from app.core.config import get_settings
        from app.services.automation_health import check_core_services

        n8n_resp = MagicMock(status_code=503)
        http_client = MagicMock()
        http_client.get = AsyncMock(return_value=n8n_resp)
        with patch(
            "app.services.automation_health.httpx.AsyncClient"
        ) as client_cls, patch(
            "app.services.automation_health.check_waha_health",
            new_callable=AsyncMock,
            return_value=False,
        ):
            client_cls.return_value.__aenter__ = AsyncMock(return_value=http_client)
            client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            services = await check_core_services(fake_supabase, get_settings())

        assert services["n8n"]["ok"] is False
        assert services["n8n"]["error"] == "HTTP 503"
        assert services["waha"]["ok"] is False
        assert services["waha"]["error"] == "no WORKING session"
