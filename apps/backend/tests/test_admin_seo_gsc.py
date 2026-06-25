"""Tests for admin SEO / GSC monitoring endpoints."""
from unittest.mock import AsyncMock, patch

from app.schemas.seo_gsc import GscHealthResponse, IndexationAuditResponse


class TestAdminSeoGsc:
    @patch("app.api.v1.admin_seo.build_gsc_health", new_callable=AsyncMock)
    def test_gsc_health_not_configured(self, mock_health, client, auth_headers, fake_supabase):
        from tests.conftest import FakeSupabaseQuery

        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(data=[{"id": "test-user-id", "role": "admin"}]),
        )
        mock_health.return_value = GscHealthResponse(
            configured=False,
            site_url="https://www.zedapply.com/",
            status="not_configured",
            message="Set GSC_SERVICE_ACCOUNT_JSON",
        )
        resp = client.get("/api/v1/admin/seo/gsc-health", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == "not_configured"

    @patch("app.api.v1.admin_seo.run_indexation_audit", new_callable=AsyncMock)
    def test_indexation_audit(self, mock_audit, client, auth_headers, fake_supabase):
        from tests.conftest import FakeSupabaseQuery

        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(data=[{"id": "test-user-id", "role": "admin"}]),
        )
        mock_audit.return_value = IndexationAuditResponse(
            site_url="https://www.zedapply.com/",
            audited_at="2026-06-24T00:00:00+00:00",
            gsc_configured=False,
            sitemap_hub_count=10,
            footer_linked_count=8,
            unlinked_hub_count=2,
            orphans=[],
        )
        resp = client.get("/api/v1/admin/seo/indexation-audit", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["sitemap_hub_count"] == 10

    @patch("app.api.v1.admin_seo._persist_snapshot", new_callable=AsyncMock)
    def test_capture_snapshot_cron(self, mock_persist, client, fake_supabase):
        from app.schemas.seo_gsc import GscSnapshotResponse

        mock_persist.return_value = GscSnapshotResponse(
            id="snap-1",
            captured_at="2026-06-24T00:00:00+00:00",
            site_url="https://www.zedapply.com/",
            configured=False,
            impressions=0,
            clicks=0,
            orphan_count=0,
            coverage={},
        )
        resp = client.post(
            "/api/v1/admin/seo/gsc-snapshot",
            headers={"INGEST_API_KEY": "test-ingest-key"},
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == "snap-1"
