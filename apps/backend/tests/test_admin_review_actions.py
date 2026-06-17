import pytest

def test_admin_review_jobs_dismiss(client, admin_headers, fake_supabase):
    from tests.conftest import FakeSupabaseQuery

    # Mock users table so require_admin passes
    fake_supabase.set_table("users", FakeSupabaseQuery([{"id": "admin-user-id", "role": "admin"}]))
    
    # Mock jobs table
    fake_supabase.set_table("jobs", FakeSupabaseQuery({"id": "test-job-123"}))
    
    # Mock admin_review_actions table
    fake_supabase.set_table("admin_review_actions", FakeSupabaseQuery([]))

    payload = {
        "reason": "Test dismiss reason",
        "reason_code": "spam"
    }

    resp = client.post(
        "/api/v1/admin/review-jobs/test-job-123/dismiss",
        json=payload,
        headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "dismissed"


def test_admin_review_jobs_patch(client, admin_headers, fake_supabase):
    from tests.conftest import FakeSupabaseQuery

    fake_supabase.set_table("users", FakeSupabaseQuery([{"id": "admin-user-id", "role": "admin"}]))
    
    existing_data = {
        "id": "test-job-123",
        "apply_url": None,
        "apply_email": None,
        "contact_phone": None,
        "closing_date": None,
        "review_reason": "pending",
        "title": "Old Title",
        "company": "Old Company",
        "description": "Old Description",
        "location": "Old Location",
        "source_url": "https://old.com",
        "employment_type": "Full-time",
        "salary_text": "1000"
    }
    fake_supabase.set_table("jobs", FakeSupabaseQuery(existing_data))

    payload = {
        "location": "New Location",
        "employment_type": "Contract",
        "salary_text": "2000"
    }

    resp = client.patch(
        "/api/v1/admin/review-jobs/test-job-123",
        json=payload,
        headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == "test-job-123"
