"""Stage 2 security remediation tests (AUDIT_2026_06_24.md)."""
from __future__ import annotations

import hashlib

import pytest

from app.services.deep_link_enricher import UnsafeFetchUrlError, assert_safe_fetch_url
from tests.conftest import FakeSupabaseQuery


def _clear_settings_cache() -> None:
    from app.core.config import get_settings

    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_env(monkeypatch):
    monkeypatch.delenv("SENTRY_ENVIRONMENT", raising=False)
    monkeypatch.delenv("LENCO_ENVIRONMENT", raising=False)
    monkeypatch.delenv("WAHA_WEBHOOK_SECRET", raising=False)
    monkeypatch.delenv("WHATSAPP_SCRAPER_WEBHOOK_TOKEN", raising=False)
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    _clear_settings_cache()
    yield
    _clear_settings_cache()


class TestWebhookProductionStartup:
    def _set_lenco_production(self, monkeypatch) -> str:
        api_key = "prod-api-key"
        webhook_secret = hashlib.sha256(api_key.encode()).hexdigest()
        monkeypatch.setenv("LENCO_ENVIRONMENT", "production")
        monkeypatch.setenv("LENCO_VERIFY_SIGNATURES", "true")
        monkeypatch.setenv("LENCO_WEBHOOK_SECRET", webhook_secret)
        monkeypatch.setenv("LENCO_API_KEY", api_key)
        monkeypatch.setenv("LENCO_PUBLIC_KEY", "pub-prod-key")
        return api_key

    def test_production_missing_waha_secret_refuses_startup(self, monkeypatch):
        from main import create_app

        self._set_lenco_production(monkeypatch)
        monkeypatch.setenv("WAHA_WEBHOOK_SECRET", "")
        monkeypatch.setenv("WHATSAPP_SCRAPER_WEBHOOK_TOKEN", "scraper-token")
        _clear_settings_cache()

        with pytest.raises(AssertionError, match="WAHA_WEBHOOK_SECRET"):
            create_app()

    def test_production_missing_scraper_token_refuses_startup(self, monkeypatch):
        from main import create_app

        self._set_lenco_production(monkeypatch)
        monkeypatch.setenv("WAHA_WEBHOOK_SECRET", "waha-secret")
        monkeypatch.setenv("WHATSAPP_SCRAPER_WEBHOOK_TOKEN", "")
        _clear_settings_cache()

        with pytest.raises(AssertionError, match="WHATSAPP_SCRAPER_WEBHOOK_TOKEN"):
            create_app()

    def test_sandbox_allows_missing_webhook_secrets(self, monkeypatch):
        from main import create_app

        monkeypatch.setenv("LENCO_ENVIRONMENT", "sandbox")
        monkeypatch.setenv("WAHA_WEBHOOK_SECRET", "")
        monkeypatch.setenv("WHATSAPP_SCRAPER_WEBHOOK_TOKEN", "")
        _clear_settings_cache()

        app = create_app()
        assert app.title == "Zed CV API"


class TestAdminSuperadminRoutes:
    def _superadmin_users(self):
        return FakeSupabaseQuery(
            data=[{"id": "admin-user-id", "phone": "+260971111111", "role": "superadmin"}]
        )

    def _admin_users(self):
        return FakeSupabaseQuery(
            data=[{"id": "admin-user-id", "phone": "+260971111111", "role": "admin"}]
        )

    def test_admin_cannot_change_user_role(self, client, admin_headers, fake_supabase):
        fake_supabase.set_table("users", self._admin_users())
        resp = client.patch(
            "/api/v1/admin/users/some-user-id/role",
            headers=admin_headers,
            json={"role": "superadmin"},
        )
        assert resp.status_code == 403

    def test_superadmin_can_change_user_role(self, client, admin_headers, fake_supabase):
        class UsersRoleQuery(FakeSupabaseQuery):
            def update(self, data):
                self._pending = data
                return self

            def eq(self, col, val):
                if col == "id" and hasattr(self, "_pending"):
                    self._data = [{"id": val, **self._pending}]
                return self

        fake_supabase.set_table(
            "users",
            UsersRoleQuery(
                data=[{"id": "admin-user-id", "phone": "+260971111111", "role": "superadmin"}]
            ),
        )
        resp = client.patch(
            "/api/v1/admin/users/target-user/role",
            headers=admin_headers,
            json={"role": "admin"},
        )
        assert resp.status_code == 200
        assert resp.json()["role"] == "admin"

    def test_admin_cannot_re_embed(self, client, admin_headers, fake_supabase):
        fake_supabase.set_table("users", self._admin_users())
        resp = client.post("/api/v1/admin/re-embed?target=jobs&limit=1", headers=admin_headers)
        assert resp.status_code == 403

    def test_admin_cannot_hard_delete_job(self, client, admin_headers, fake_supabase):
        fake_supabase.set_table("users", self._admin_users())
        fake_supabase.set_table(
            "jobs",
            FakeSupabaseQuery(data=[{"id": "job-1", "title": "Test Job"}]),
        )
        resp = client.delete("/api/v1/admin/jobs/job-1/hard-delete", headers=admin_headers)
        assert resp.status_code == 403


class TestAdminIngestKeySplit:
    def test_ingest_key_rejected_for_tier_patch_when_admin_key_set(
        self, client, fake_supabase, monkeypatch
    ):
        from app.services import tier_config as tier_config_svc
        from tests.conftest import FakeSupabaseQuery
        from tests.test_tier_config_admin import _TierConfigQuery

        monkeypatch.setenv("ADMIN_API_KEY", "admin-only-key")
        monkeypatch.setenv("INGEST_API_KEY", "test-ingest-key")
        _clear_settings_cache()

        tier_config_svc.clear_tier_config_cache()
        fake_supabase.set_table("tier_config", _TierConfigQuery())

        resp = client.patch(
            "/api/v1/admin/tiers/starter",
            headers={"X-INGEST-API-KEY": "test-ingest-key"},
            json={"price_ngwee": 13000, "matches_limit": 55},
        )
        assert resp.status_code == 401

    def test_ingest_key_accepted_for_cron_when_admin_key_set(
        self, client, fake_supabase, monkeypatch
    ):
        monkeypatch.setenv("ADMIN_API_KEY", "admin-only-key")
        monkeypatch.setenv("INGEST_API_KEY", "test-ingest-key")
        _clear_settings_cache()

        resp = client.post(
            "/api/v1/admin/check-review-queue",
            headers={"X-INGEST-API-KEY": "test-ingest-key"},
        )
        assert resp.status_code == 200

    def test_scrape_trigger_accepts_ingest_key(self, client, fake_supabase, monkeypatch):
        from unittest.mock import AsyncMock, patch

        monkeypatch.setenv("INGEST_API_KEY", "test-ingest-key")
        _clear_settings_cache()

        with patch(
            "app.api.v1.admin_scrape.trigger_scrape_targets",
            new_callable=AsyncMock,
            return_value={"triggered": 0},
        ):
            resp = client.post(
                "/api/v1/admin/scrape-targets/trigger",
                headers={"X-INGEST-API-KEY": "test-ingest-key"},
            )
        assert resp.status_code == 200


class TestConstantTimeKeyCompare:
    def test_compare_digest_used_for_ingest(self):
        from app.core.admin_auth import constant_time_key_match

        assert constant_time_key_match("test-ingest-key", "test-ingest-key")
        assert not constant_time_key_match("wrong", "test-ingest-key")
        assert not constant_time_key_match(None, "test-ingest-key")


class TestSsrfDeepLink:
    def test_blocks_localhost(self):
        with pytest.raises(UnsafeFetchUrlError):
            assert_safe_fetch_url("http://localhost/jobs")

    def test_blocks_private_ip_literal(self):
        with pytest.raises(UnsafeFetchUrlError):
            assert_safe_fetch_url("http://127.0.0.1/admin")

    def test_blocks_metadata_host(self):
        with pytest.raises(UnsafeFetchUrlError):
            assert_safe_fetch_url("http://metadata.google.internal/computeMetadata/v1/")

    def test_allows_public_https(self):
        # Should not raise for a normal public hostname
        assert_safe_fetch_url("https://www.gozambiajobs.com/jobs")
