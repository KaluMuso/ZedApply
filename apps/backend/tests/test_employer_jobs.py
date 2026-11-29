"""Employer pay-per-post job listings."""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from jose import jwt

from tests.conftest import FakeSupabaseQuery


EMPLOYER_ID = "11111111-1111-1111-1111-111111111111"
JOB_ID = "22222222-2222-2222-2222-222222222222"
OWNER_ID = "owner-a"


def _token(user_id: str) -> str:
    import os

    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "phone": "+260970000000",
            "exp": now + timedelta(hours=1),
            "iat": now,
        },
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )


def _headers(user_id: str = OWNER_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(user_id)}"}


@pytest.fixture
def employer_jobs_setup(fake_supabase):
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
            data=[
                {
                    "id": EMPLOYER_ID,
                    "company_name": "ABC Personnel",
                    "verified": False,
                }
            ]
        ),
    )
    fake_supabase.set_table("job_fingerprints", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("job_skills", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("jobs", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("payments", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("subscriptions", FakeSupabaseQuery(data=[]))
    return fake_supabase


class TestEmployerJobPosting:
    @patch("app.services.employer_jobs.generate_embedding", new_callable=AsyncMock)
    @patch("app.services.employer_jobs.resolve_skill_ids", new_callable=AsyncMock)
    def test_create_draft_job(self, mock_skills, mock_embed, client, employer_jobs_setup):
        mock_embed.return_value = [0.1] * 768
        mock_skills.return_value = []

        resp = client.post(
            "/api/v1/employers/jobs",
            headers=_headers(),
            json={
                "title": "Finance Manager",
                "description": "We need an experienced finance manager for our Lusaka office.",
                "location": "Lusaka",
                "apply_email": "hr@abc.co.zm",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["title"] == "Finance Manager"
        assert body["is_active"] is False
        assert body["listing_paid_at"] is None

    def test_list_jobs_empty(self, client, employer_jobs_setup):
        resp = client.get("/api/v1/employers/jobs", headers=_headers())
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    @patch("app.api.v1.employer_jobs.get_settings")
    def test_checkout_returns_lenco_params(self, mock_settings, client, employer_jobs_setup):
        mock_settings.return_value = MagicMock(lenco_public_key="pk_test_abc")

        employer_jobs_setup.set_table(
            "jobs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": JOB_ID,
                        "employer_id": EMPLOYER_ID,
                        "title": "Draft role",
                        "listing_paid_at": None,
                        "is_active": False,
                    }
                ]
            ),
        )

        resp = client.post(
            f"/api/v1/employers/jobs/{JOB_ID}/checkout",
            headers=_headers(),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["job_id"] == JOB_ID
        assert body["amount_ngwee"] == 50000
        assert body["reference"].startswith(f"zedapply-empjob-{EMPLOYER_ID}-{JOB_ID}-")

    @patch("app.services.employer_job_billing.fetch_collection_status", new_callable=AsyncMock)
    @patch("app.services.employer_job_billing.publish_paid_employer_job", new_callable=AsyncMock)
    def test_verify_payment_publishes_job(
        self, mock_publish, mock_fetch, client, employer_jobs_setup
    ):
        mock_fetch.return_value = {
            "status": "successful",
            "amount": "500.00",
            "currency": "ZMW",
        }
        employer_jobs_setup.set_table(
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

        reference = f"zedapply-empjob-{EMPLOYER_ID}-{JOB_ID}-1710000000"
        resp = client.post(
            f"/api/v1/employers/jobs/{JOB_ID}/verify-payment",
            headers=_headers(),
            json={"reference": reference},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"
        mock_publish.assert_awaited_once()

    def test_viewer_cannot_create_job(self, client, employer_jobs_setup):
        employer_jobs_setup.set_table(
            "employer_users",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "seat-v",
                        "employer_id": EMPLOYER_ID,
                        "user_id": "viewer-1",
                        "role": "viewer",
                        "accepted_at": "2026-01-01T00:00:00Z",
                    }
                ]
            ),
        )
        resp = client.post(
            "/api/v1/employers/jobs",
            headers=_headers("viewer-1"),
            json={
                "title": "Blocked role",
                "description": "This should not be allowed for viewer seats.",
                "apply_url": "https://example.com/apply",
            },
        )
        assert resp.status_code == 403
