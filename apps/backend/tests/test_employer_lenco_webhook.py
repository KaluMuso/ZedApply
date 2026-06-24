"""Employer Lenco webhook — server-side subscription activation."""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from unittest.mock import patch

from tests.conftest import FakeSupabaseQuery
from tests.test_webhooks import _UpdateSpyQuery
from app.services.employer_lenco_webhook import (
    create_pending_employer_payment,
    is_employer_lenco_reference,
    resolve_employer_tier_from_amount,
)

TEST_API_KEY = "test-lenco-api-secret-key"


def _webhook_hash_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()


def _sign(body: bytes, api_key: str = TEST_API_KEY) -> str:
    return hmac.new(
        _webhook_hash_key(api_key).encode(),
        body,
        hashlib.sha512,
    ).hexdigest()


class TestEmployerLencoHelpers:
    def test_is_employer_reference(self):
        assert is_employer_lenco_reference("zedapply-emp-abc-1") is True
        assert is_employer_lenco_reference("zedapply-user-ref") is False

    def test_tier_from_amount(self):
        assert resolve_employer_tier_from_amount(50000) == "lite"
        assert resolve_employer_tier_from_amount(250000) == "pro"

    def test_create_pending_payment(self, fake_supabase):
        employer_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        ref = f"zedapply-emp-{employer_id}-1717000000"
        payments_q = FakeSupabaseQuery(data=[])
        fake_supabase.set_table("payments", payments_q)

        row = create_pending_employer_payment(
            fake_supabase,
            user_id=user_id,
            employer_id=employer_id,
            tier="lite",
            reference=ref,
            amount_ngwee=50000,
        )
        assert row is not None
        assert payments_q._data[0]["provider_ref"] == ref
        assert payments_q._data[0]["status"] == "pending"
        assert payments_q._data[0]["webhook_data"]["employer_id"] == employer_id
        assert payments_q._data[0]["webhook_data"]["payment_kind"] == "employer_subscription"


class TestEmployerLencoWebhookRoute:
    def _post_lenco(self, client, body_dict: dict, *, sig: str | None = None):
        body_bytes = json.dumps(body_dict).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if sig is not None:
            headers["x-lenco-signature"] = sig
        return client.post(
            "/api/v1/webhooks/lenco",
            headers=headers,
            content=body_bytes,
        )

    def test_employer_webhook_activates_subscription(
        self, client, fake_supabase, monkeypatch
    ):
        from app.core.config import get_settings

        get_settings.cache_clear()
        monkeypatch.setenv("LENCO_API_KEY", TEST_API_KEY)

        employer_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        company_ref = f"zedapply-emp-{employer_id}-1717000000"
        body_dict = {
            "event": "collection.successful",
            "data": {
                "reference": company_ref,
                "transactionRef": "LEN-emp-1",
                "status": "successful",
                "amount": 50000,
            },
        }
        body_bytes = json.dumps(body_dict).encode("utf-8")

        payments_spy = _UpdateSpyQuery(
            data=[
                {
                    "id": "pay-emp-1",
                    "user_id": user_id,
                    "amount": 50000,
                    "status": "pending",
                    "provider_ref": company_ref,
                    "webhook_data": {
                        "employer_id": employer_id,
                        "employer_tier": "lite",
                        "payment_kind": "employer_subscription",
                    },
                }
            ]
        )
        subs_spy = _UpdateSpyQuery(data=[])
        fake_supabase.set_table("payments", payments_spy)
        fake_supabase.set_table("employer_subscriptions", subs_spy)

        resp = client.post(
            "/api/v1/webhooks/lenco",
            headers={
                "x-lenco-signature": _sign(body_bytes),
                "Content-Type": "application/json",
            },
            content=body_bytes,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"
        assert subs_spy.update_calls or subs_spy._data

    def test_employer_webhook_idempotent_when_already_completed(
        self, client, fake_supabase, monkeypatch
    ):
        from app.core.config import get_settings

        get_settings.cache_clear()
        monkeypatch.setenv("LENCO_API_KEY", TEST_API_KEY)

        employer_id = str(uuid.uuid4())
        company_ref = f"zedapply-emp-{employer_id}-1717000001"
        body_dict = {
            "event": "collection.successful",
            "data": {
                "reference": company_ref,
                "status": "successful",
                "amount": 50000,
            },
        }
        body_bytes = json.dumps(body_dict).encode("utf-8")

        fake_supabase.set_table(
            "payments",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "pay-done",
                        "user_id": str(uuid.uuid4()),
                        "amount": 50000,
                        "status": "completed",
                        "provider_ref": company_ref,
                        "webhook_data": {"employer_id": employer_id, "employer_tier": "lite"},
                    }
                ]
            ),
        )

        resp = client.post(
            "/api/v1/webhooks/lenco",
            headers={
                "x-lenco-signature": _sign(body_bytes),
                "Content-Type": "application/json",
            },
            content=body_bytes,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "already_processed"

    def test_employer_webhook_creates_pending_when_missing_row(
        self, client, fake_supabase, monkeypatch
    ):
        from app.core.config import get_settings

        get_settings.cache_clear()
        monkeypatch.setenv("LENCO_API_KEY", TEST_API_KEY)

        employer_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        company_ref = f"zedapply-emp-{employer_id}-1717000002"
        body_dict = {
            "event": "collection.successful",
            "data": {
                "reference": company_ref,
                "transactionRef": "LEN-emp-legacy",
                "status": "successful",
                "amount": 250000,
            },
        }
        body_bytes = json.dumps(body_dict).encode("utf-8")

        payments_q = FakeSupabaseQuery(data=[])
        subs_spy = _UpdateSpyQuery(data=[])
        fake_supabase.set_table("payments", payments_q)
        fake_supabase.set_table(
            "employer_users",
            FakeSupabaseQuery(
                data=[{"employer_id": employer_id, "user_id": user_id, "role": "owner"}]
            ),
        )
        fake_supabase.set_table("employer_subscriptions", subs_spy)

        resp = client.post(
            "/api/v1/webhooks/lenco",
            headers={
                "x-lenco-signature": _sign(body_bytes),
                "Content-Type": "application/json",
            },
            content=body_bytes,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"
        assert payments_q._data[0]["provider_ref"] == company_ref

    def test_employer_webhook_failed_marks_payment_failed(
        self, client, fake_supabase, monkeypatch
    ):
        from app.core.config import get_settings

        get_settings.cache_clear()
        monkeypatch.setenv("LENCO_API_KEY", TEST_API_KEY)

        employer_id = str(uuid.uuid4())
        company_ref = f"zedapply-emp-{employer_id}-1717000003"
        body_dict = {
            "event": "collection.failed",
            "data": {"reference": company_ref, "status": "failed"},
        }
        body_bytes = json.dumps(body_dict).encode("utf-8")

        payments_spy = _UpdateSpyQuery(
            data=[
                {
                    "id": "pay-fail",
                    "user_id": str(uuid.uuid4()),
                    "amount": 50000,
                    "status": "pending",
                    "provider_ref": company_ref,
                    "webhook_data": {"employer_id": employer_id, "employer_tier": "lite"},
                }
            ]
        )
        fake_supabase.set_table("payments", payments_spy)

        resp = client.post(
            "/api/v1/webhooks/lenco",
            headers={
                "x-lenco-signature": _sign(body_bytes),
                "Content-Type": "application/json",
            },
            content=body_bytes,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "failed"
        assert payments_spy.update_calls[-1]["status"] == "failed"
