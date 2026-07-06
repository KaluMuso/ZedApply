"""Tests for POST /api/v1/admin/ops/error-alert (n8n hourly ops alerts)."""
from app.api.v1.admin_ops import _hour_bucket_key
from tests.conftest import FakeSupabaseQuery

INGEST_HEADERS = {"INGEST_API_KEY": "test-ingest-key"}

PAYLOAD = {
    "workflow": "Zambia Job Scraper",
    "node": "Parse Jobs",
    "error": "connect ECONNREFUSED backend:8000",
    "execution_id": "12345",
}


class TestOpsErrorAlertAuth:
    def test_rejects_missing_key(self, client):
        resp = client.post("/api/v1/admin/ops/error-alert", json=PAYLOAD)
        assert resp.status_code == 401

    def test_rejects_wrong_key(self, client):
        resp = client.post(
            "/api/v1/admin/ops/error-alert",
            json=PAYLOAD,
            headers={"INGEST_API_KEY": "wrong"},
        )
        assert resp.status_code == 401


class TestOpsErrorAlert:
    def test_first_failure_queues_alert(self, client, fake_supabase):
        queue = FakeSupabaseQuery()
        fake_supabase.set_table("notification_queue", queue)

        resp = client.post(
            "/api/v1/admin/ops/error-alert", json=PAYLOAD, headers=INGEST_HEADERS
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["queued"] is True
        assert body["queue_id"]

        assert len(queue._data) == 1
        row = queue._data[0]
        assert row["message_type"] == "ops_alert"
        assert row["idempotency_key"] == _hour_bucket_key("Zambia Job Scraper")
        assert "Zambia Job Scraper" in row["body"]
        assert "connect ECONNREFUSED" in row["body"]
        assert row["metadata"]["execution_id"] == "12345"
        # Alert goes to the operator's 1:1 WhatsApp.
        assert row["destination"].endswith("@c.us")

    def test_second_failure_same_hour_dedupes(self, client, fake_supabase):
        queue = FakeSupabaseQuery()
        fake_supabase.set_table("notification_queue", queue)

        first = client.post(
            "/api/v1/admin/ops/error-alert", json=PAYLOAD, headers=INGEST_HEADERS
        )
        second = client.post(
            "/api/v1/admin/ops/error-alert",
            json={**PAYLOAD, "error": "different later error"},
            headers=INGEST_HEADERS,
        )
        assert first.json()["queued"] is True
        assert second.status_code == 200
        assert second.json()["queued"] is False
        # Idempotency key match returned the existing row — still ONE insert.
        assert len(queue._data) == 1
        assert second.json()["queue_id"] == first.json()["queue_id"]

    def test_error_truncated_to_200_chars_in_body(self, client, fake_supabase):
        queue = FakeSupabaseQuery()
        fake_supabase.set_table("notification_queue", queue)
        long_error = "x" * 1500
        resp = client.post(
            "/api/v1/admin/ops/error-alert",
            json={"workflow": "wf", "error": long_error},
            headers=INGEST_HEADERS,
        )
        assert resp.status_code == 200
        body = queue._data[0]["body"]
        assert "x" * 200 in body
        assert "x" * 201 not in body

    def test_validation_requires_workflow_and_error(self, client):
        resp = client.post(
            "/api/v1/admin/ops/error-alert",
            json={"node": "n"},
            headers=INGEST_HEADERS,
        )
        assert resp.status_code == 422


class TestHourBucketKey:
    def test_key_shape(self):
        key = _hour_bucket_key("My Workflow")
        assert key.startswith("n8n-errors-My Workflow-")
        # UTC hour bucket: YYYY-MM-DDTHH suffix.
        suffix = key.rsplit("-", 3)
        assert len(suffix[-1]) == 5  # "DDTHH"
