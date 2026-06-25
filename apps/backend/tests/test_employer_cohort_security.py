"""Employer cohort shortlist — PII and access-control guards."""
from __future__ import annotations

import pytest

from tests.conftest import FakeSupabase, FakeSupabaseQuery


EMPLOYER_ID = "emp-001"
MEMBER_ID = "member-001"
INSTITUTION_ID = "inst-001"
COHORT_ID = "cohort-001"


@pytest.fixture
def cohort_supabase(fake_supabase):
    fake_supabase.set_table(
        "employer_users",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "seat-1",
                    "employer_id": EMPLOYER_ID,
                    "user_id": "test-user-id",
                    "role": "owner",
                    "accepted_at": "2026-01-01T00:00:00Z",
                }
            ]
        ),
    )
    fake_supabase.set_table(
        "employers",
        FakeSupabaseQuery(data=[{"id": EMPLOYER_ID, "company_name": "Test Co", "verified": True}]),
    )
    fake_supabase.set_table(
        "employer_cohort_requests",
        FakeSupabaseQuery(data=[]),
    )
    fake_supabase.set_table(
        "cohort_members",
        FakeSupabaseQuery(
            data=[
                {
                    "id": MEMBER_ID,
                    "cohort_id": COHORT_ID,
                    "full_name": "Student A",
                    "phone": "+260971234567",
                    "trade": "Electrical",
                    "program": "TVET",
                    "placement_status": "pending",
                    "institution_cohorts": {"institution_id": INSTITUTION_ID},
                }
            ]
        ),
    )
    fake_supabase.set_table("institution_cohorts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("employer_talent_shortlists", FakeSupabaseQuery(data=[]))
    return fake_supabase


def test_shortlist_rejects_without_approved_request(client, auth_headers, cohort_supabase):
    resp = client.post(
        "/api/v1/employers/cohorts/shortlist",
        headers=auth_headers,
        json={"cohort_member_id": MEMBER_ID},
    )
    assert resp.status_code == 403


def test_list_shortlist_omits_phone(client, auth_headers, cohort_supabase):
    cohort_supabase.set_table(
        "employer_talent_shortlists",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "sl-1",
                    "employer_id": EMPLOYER_ID,
                    "cohort_member_id": MEMBER_ID,
                    "cohort_members": {
                        "full_name": "Student A",
                        "trade": "Electrical",
                        "program": "TVET",
                        "placement_status": "pending",
                    },
                }
            ]
        ),
    )
    resp = client.get("/api/v1/employers/cohorts/shortlist", headers=auth_headers)
    assert resp.status_code == 200
    member = resp.json()["items"][0]["cohort_members"]
    assert "phone" not in member


def test_talent_pools_empty_without_approved_request(client, auth_headers, cohort_supabase):
    resp = client.get("/api/v1/employers/cohorts/talent-pools", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["items"] == []
