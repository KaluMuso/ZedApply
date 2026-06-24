"""Tests for institution admin + portal endpoints."""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeSupabaseQuery


@pytest.fixture
def institutions_supabase(fake_supabase):
    fake_supabase.set_table(
        "institutions",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "inst-001",
                    "name": "Pilot TVET",
                    "slug": "pilot-tvet",
                    "institution_type": "tvet",
                    "province": "Lusaka",
                    "is_active": True,
                }
            ]
        ),
    )
    fake_supabase.set_table("cohorts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("institution_members", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("institution_invites", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[{"id": "admin-user-id", "phone": "+260971111111", "role": "superadmin"}]
        ),
    )
    return fake_supabase


def test_list_institutions_requires_admin(client):
    resp = client.get("/api/v1/admin/institutions")
    assert resp.status_code in (401, 403)


def test_list_institutions(client, admin_headers, institutions_supabase):
    resp = client.get("/api/v1/admin/institutions", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"][0]["name"] == "Pilot TVET"


def test_create_institution(client, admin_headers, fake_supabase):
    fake_supabase.set_table("institutions", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[{"id": "admin-user-id", "phone": "+260971111111", "role": "superadmin"}]
        ),
    )
    resp = client.post(
        "/api/v1/admin/institutions",
        headers=admin_headers,
        json={
            "name": "New College",
            "institution_type": "trades_college",
            "province": "Copperbelt",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["slug"] == "new-college"


def test_import_cohort_csv(client, admin_headers, institutions_supabase):
    institutions_supabase.set_table(
        "cohorts",
        FakeSupabaseQuery(
            data=[{"id": "cohort-001", "institution_id": "inst-001", "name": "2026 Trades"}]
        ),
    )
    csv_content = "Phone,Email,Full Name\n+260971234567,test@example.com,Test Student\n"
    resp = client.post(
        "/api/v1/admin/institutions/inst-001/cohorts/cohort-001/import-csv",
        headers=admin_headers,
        files={"file": ("students.csv", io.BytesIO(csv_content.encode()), "text/csv")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["invites_created"] >= 0


def test_institution_me_requires_membership(client, auth_headers, fake_supabase):
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[{"id": "test-user-id", "phone": "+260971234567", "role": "user"}]
        ),
    )
    fake_supabase.set_table("institution_members", FakeSupabaseQuery(data=[]))
    resp = client.get("/api/v1/institutions/me", headers=auth_headers)
    assert resp.status_code == 404


def test_placements_apprenticeships_public(client, fake_supabase):
    fake_supabase.set_table(
        "jobs",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "job-1",
                    "title": "Mining Apprentice",
                    "company": "ZCCM",
                    "employment_type": "apprenticeship",
                    "is_active": True,
                }
            ],
            count=1,
        ),
    )
    resp = client.get("/api/v1/placements/apprenticeships")
    assert resp.status_code == 200
    assert resp.json()["employment_type"] == "apprenticeship"
