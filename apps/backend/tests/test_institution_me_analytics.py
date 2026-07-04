"""Institution portal aggregate + cohort analytics (audit fixes).

Previously GET /institutions/me matched the public /institutions/{id} lookup
with id="me" (500/redirect → whole portal unreachable) and cohort analytics
had no backend route (404 → cohort detail page broken)."""
from __future__ import annotations

import pytest

from tests.conftest import FakeSupabaseQuery


@pytest.fixture
def institutions_supabase(fake_supabase):
    fake_supabase.set_table(
        "training_institutions",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "inst-001",
                    "name": "Pilot TVET",
                    "slug": "pilot-tvet",
                    "institution_type": "teveta",
                    "province": "Lusaka",
                    "programs": [],
                    "is_verified": False,
                }
            ]
        ),
    )
    fake_supabase.set_table("institution_cohorts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("cohort_members", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("institution_admins", FakeSupabaseQuery(data=[]))
    return fake_supabase


def _seat(role: str = "admin") -> FakeSupabaseQuery:
    return FakeSupabaseQuery(
        data=[
            {
                "id": "seat-1",
                "user_id": "test-user-id",
                "institution_id": "inst-001",
                "role": role,
            }
        ]
    )


def test_institution_me_returns_membership(client, auth_headers, institutions_supabase):
    institutions_supabase.set_table("institution_admins", _seat("coordinator"))
    institutions_supabase.set_table(
        "institution_cohorts",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "c-1",
                    "institution_id": "inst-001",
                    "name": "2026 Welders",
                    "status": "active",
                    "program_name": "Welding",
                    "expected_size": 30,
                }
            ]
        ),
    )
    resp = client.get("/api/v1/institutions/me", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["institution"]["id"] == "inst-001"
    assert body["institution"]["slug"] == "pilot-tvet"
    assert body["my_role"] == "coordinator"
    assert len(body["cohorts"]) == 1
    assert body["cohorts"][0]["program_type"] == "Welding"
    assert body["cohorts"][0]["expected_headcount"] == 30


def test_cohort_analytics_computes_from_members(
    client, auth_headers, institutions_supabase
):
    institutions_supabase.set_table("institution_admins", _seat("admin"))
    institutions_supabase.set_table(
        "institution_cohorts",
        FakeSupabaseQuery(
            data=[{"id": "c-1", "institution_id": "inst-001", "name": "2026 Welders"}]
        ),
    )
    institutions_supabase.set_table(
        "cohort_members",
        FakeSupabaseQuery(
            data=[
                {
                    "user_id": "u1",
                    "placement_status": "placed",
                    "matched_at": "2026-01-01",
                    "placed_at": "2026-02-01",
                    "onboarding_whatsapp_sent_at": "2026-01-01",
                },
                {
                    "user_id": "u2",
                    "placement_status": "matched",
                    "matched_at": "2026-01-05",
                    "placed_at": None,
                    "onboarding_whatsapp_sent_at": "2026-01-01",
                },
                {
                    "user_id": None,
                    "placement_status": "pending",
                    "matched_at": None,
                    "placed_at": None,
                    "onboarding_whatsapp_sent_at": None,
                },
            ]
        ),
    )
    resp = client.get(
        "/api/v1/institutions/me/cohorts/c-1/analytics", headers=auth_headers
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cohort_name"] == "2026 Welders"
    assert body["total_students"] == 3
    assert body["placed"] == 1
    assert body["first_match"] == 2
    assert body["active_students"] == 2
    assert body["invited_students"] == 2
    assert body["placement_rate"] == round(1 / 3 * 100, 1)


def test_cohort_analytics_404_for_unknown_cohort(
    client, auth_headers, institutions_supabase
):
    institutions_supabase.set_table("institution_admins", _seat("admin"))
    institutions_supabase.set_table("institution_cohorts", FakeSupabaseQuery(data=[]))
    resp = client.get(
        "/api/v1/institutions/me/cohorts/not-mine/analytics", headers=auth_headers
    )
    assert resp.status_code == 404
