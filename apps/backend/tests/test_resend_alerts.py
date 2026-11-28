"""Resend failure alerting and hourly health probe."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.email_delivery import RESEND_API_KEY_INVALID, classify_resend_error


class TestClassifyResendError:
    def test_maps_403_to_invalid_key(self):
        assert classify_resend_error(Exception("403 Forbidden")) == RESEND_API_KEY_INVALID


class TestReportResendFailure:
    def test_capture_message_on_sentry(self, monkeypatch):
        from app.services.resend_alerts import report_resend_failure

        calls: list[str] = []

        class FakeScope:
            def set_tag(self, *args, **kwargs):
                pass

            def set_context(self, *args, **kwargs):
                pass

            fingerprint = None

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

        fake_sdk = MagicMock()
        fake_sdk.new_scope.return_value = FakeScope()
        fake_sdk.capture_message = lambda msg, level="error": calls.append(msg)
        monkeypatch.setattr("sentry_sdk.new_scope", fake_sdk.new_scope)
        monkeypatch.setattr("sentry_sdk.capture_message", fake_sdk.capture_message)

        report_resend_failure("test failure", context={"code": RESEND_API_KEY_INVALID})
        assert calls and "test failure" in calls[0]


class TestResendHealthProbeEndpoint:
    @patch("app.api.v1.admin_ingest.queue_resend_ops_whatsapp_alert", new_callable=AsyncMock)
    @patch("app.api.v1.admin_ingest.check_resend_health")
    def test_probe_503_when_resend_unhealthy(
        self, mock_health, mock_wa, client, fake_supabase
    ):
        from app.services.email_delivery import ResendHealthReport

        mock_health.return_value = ResendHealthReport(
            status="error",
            code=RESEND_API_KEY_INVALID,
            message="403 API key is invalid",
            api_key_configured=True,
            from_email="Zed CV <info@vergeo.company>",
            from_domain="vergeo.company",
            domain_verified=None,
        )
        mock_wa.return_value = "q-1"

        resp = client.post(
            "/api/v1/admin/resend/health-probe",
            headers={"INGEST_API_KEY": "test-ingest-key"},
        )
        assert resp.status_code == 503
        assert RESEND_API_KEY_INVALID in str(resp.json())
        mock_wa.assert_awaited_once()