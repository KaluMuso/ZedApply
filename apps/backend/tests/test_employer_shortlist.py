"""Employer pay-per-shortlist credit packs and job match unlocks."""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from jose import jwt

from tests.conftest import FakeSupabaseQuery


EMPLOYER_ID = "11111111-1111-1111-1111-111111111111"
JOB_ID = "22222222-2222-2222-2222-222222222222"
CAND_ID = "33333333-3333-3333-3333-333333333333"
MATCH_ID = "44444444-4444-4444-4444-444444444444"
OWNER_ID = "owner-a"


def _token(user_id: str) -> str:
    import os

    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "phone": "+260971234567",
            "exp": now + timedelta(hours=1),
            "iat": now,
        },
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )


def _headers(user_id: str = OWNER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(user_id)}"}


@pytest.fixture
def shortlist_setup(fake_supabase):
    fake_supabase.set_table(
        "employer_users",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "seat-a",
                    "employer_id": EMPLOYER_ID,
                    "user_id": OWNER_ID,
                    "role": "owner",
                    "accepted_at": "2026-01-01T00:00:00Z",
                }
            ]
        ),
    )
    fake_supabase.set_table(
        "employers",
        FakeSupabaseQuery(
            data=[{"id": EMPLOYER_ID, "company_name": "ABC Personnel", "verified": False}]
        ),
    )
    fake_supabase.set_table("employer_shortlist_wallets", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("employer_shortlist_unlocks", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("payments", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("subscriptions", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("cv_access_audit", FakeSupabaseQuery(data=[]))
    return fake_supabase


class TestEmployerShortlist:
    def test_credits_balance_defaults_zero(self, client, shortlist_setup):
        resp = client.get("/api/v1/employers/me/shortlist-credits", headers=_headers())
        assert resp.status_code == 200
        body = resp.json()
        assert body["credits_balance"] == 0
        assert body["pack_credits"] == 20
        assert body["pack_price_ngwee"] == 250000

    @patch("app.api.v1.employer_shortlist.get_settings")
    def test_shortlist_checkout(self, mock_settings, client, shortlist_setup):
        mock_settings.return_value = MagicMock(lenco_public_key="pk_test_abc")
        resp = client.post(
            "/api/v1/employers/me/shortlist-credits/checkout",
            headers=_headers(),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["amount_ngwee"] == 250000
        assert body["credits"] == 20
        assert body["reference"].startswith(f"zedapply-empshort-{EMPLOYER_ID}-")

    def test_job_shortlist_requires_published_job(self, client, shortlist_setup):
        shortlist_setup.set_table(
            "jobs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": JOB_ID,
                        "employer_id": EMPLOYER_ID,
                        "title": "Finance Manager",
                        "listing_paid_at": None,
                        "is_active": False,
                    }
                ]
            ),
        )
        resp = client.get(
            f"/api/v1/employers/jobs/{JOB_ID}/shortlist",
            headers=_headers(),
        )
        assert resp.status_code == 402

    def test_job_shortlist_lists_matches(self, client, shortlist_setup):
        shortlist_setup.set_table(
            "jobs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": JOB_ID,
                        "employer_id": EMPLOYER_ID,
                        "title": "Finance Manager",
                        "listing_paid_at": "2026-06-01T00:00:00Z",
                        "is_active": True,
                    }
                ]
            ),
        )
        shortlist_setup.set_table(
            "matches",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": MATCH_ID,
                        "user_id": CAND_ID,
                        "job_id": JOB_ID,
                        "score": 72.5,
                        "matched_skills": ["accounting", "excel"],
                        "missing_skills": ["sage"],
                    }
                ]
            ),
        )
        shortlist_setup.set_table(
            "users",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": CAND_ID,
                        "location": "Lusaka",
                        "years_experience": 5,
                        "full_name": "Jane Doe",
                        "phone": "+260973333333",
                        "email": "jane@example.com",
                        "profile_visible_to_employers": True,
                        "is_active": True,
                    }
                ]
            ),
        )
        shortlist_setup.set_table(
            "cvs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "cv-1",
                        "user_id": CAND_ID,
                        "is_primary": True,
                        "parsed_data": {
                            "headline": "Senior Accountant",
                            "skills": ["accounting", "excel"],
                        },
                    }
                ]
            ),
        )

        resp = client.get(
            f"/api/v1/employers/jobs/{JOB_ID}/shortlist",
            headers=_headers(),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["candidates"][0]["unlocked"] is False
        assert body["candidates"][0]["full_name"] is None

    @patch(
        "app.services.employer_job_shortlist.debit_shortlist_credit",
        return_value=19,
    )
    @patch(
        "app.services.employer_job_shortlist.get_shortlist_wallet",
        return_value={"credits_balance": 20, "credits_purchased_total": 20},
    )
    def test_unlock_reveals_contact(self, mock_wallet, mock_debit, client, shortlist_setup):
        shortlist_setup.set_table(
            "jobs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": JOB_ID,
                        "employer_id": EMPLOYER_ID,
                        "title": "Finance Manager",
                        "listing_paid_at": "2026-06-01T00:00:00Z",
                        "is_active": True,
                    }
                ]
            ),
        )
        shortlist_setup.set_table(
            "matches",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": MATCH_ID,
                        "user_id": CAND_ID,
                        "job_id": JOB_ID,
                        "score": 72.5,
                        "matched_skills": ["accounting"],
                        "missing_skills": [],
                    }
                ]
            ),
        )
        shortlist_setup.set_table(
            "users",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": CAND_ID,
                        "location": "Lusaka",
                        "years_experience": 5,
                        "full_name": "Jane Doe",
                        "phone": "+260973333333",
                        "email": "jane@example.com",
                        "profile_visible_to_employers": True,
                        "is_active": True,
                    }
                ]
            ),
        )
        shortlist_setup.set_table(
            "cvs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "cv-1",
                        "user_id": CAND_ID,
                        "is_primary": True,
                        "parsed_data": {"headline": "Senior Accountant"},
                    }
                ]
            ),
        )

        resp = client.post(
            f"/api/v1/employers/jobs/{JOB_ID}/shortlist/{CAND_ID}/unlock",
            headers=_headers(),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["candidate"]["full_name"] == "Jane Doe"
        assert body["candidate"]["phone"] == "+260973333333"
        mock_debit.assert_called_once()

    @patch("app.services.employer_shortlist_billing.fetch_collection_status", new_callable=AsyncMock)
    def test_verify_payment_adds_credits(self, mock_fetch, client, shortlist_setup):
        mock_fetch.return_value = {
            "status": "successful",
            "amount": "2500.00",
            "currency": "ZMW",
        }
        reference = f"zedapply-empshort-{EMPLOYER_ID}-1710000000"
        resp = client.post(
            "/api/v1/employers/me/shortlist-credits/verify-payment",
            headers=_headers(),
            json={"reference": reference},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["credits_added"] == 20
        assert body["credits_balance"] == 20
