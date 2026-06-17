import pytest
from unittest.mock import AsyncMock, MagicMock, patch

def test_admin_review_jobs_dismiss(client, admin_headers):
    # Mock supabase client
    mock_supabase = MagicMock()
    
    # Mock existing job check
    mock_supabase.table().select().eq().single().execute().data = {"id": "test-job-123"}
    
    # Mock update
    mock_supabase.table().update().eq().execute().data = [{"id": "test-job-123"}]

    def fake_get_supabase():
        return mock_supabase

    from app.main import app
    from app.core.deps import get_supabase
    
    app.dependency_overrides[get_supabase] = fake_get_supabase

    payload = {
        "reason": "Test dismiss reason",
        "reason_code": "spam"
    }

    try:
        resp = client.post(
            "/api/v1/admin/review-jobs/test-job-123/dismiss",
            json=payload,
            headers=admin_headers
        )
        assert resp.status_code == 204
    finally:
        app.dependency_overrides.pop(get_supabase, None)

def test_admin_review_jobs_patch(client, admin_headers):
    mock_supabase = MagicMock()
    
    existing_data = {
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
    
    mock_supabase.table().select().eq().single().execute().data = existing_data
    mock_supabase.table().update().eq().execute().data = [{"id": "test-job-123"}]

    def fake_get_supabase():
        return mock_supabase

    from app.main import app
    from app.core.deps import get_supabase
    
    app.dependency_overrides[get_supabase] = fake_get_supabase

    payload = {
        "location": "New Location",
        "employment_type": "Contract",
        "salary_text": "2000"
    }

    try:
        resp = client.patch(
            "/api/v1/admin/review-jobs/test-job-123",
            json=payload,
            headers=admin_headers
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == "test-job-123"
    finally:
        app.dependency_overrides.pop(get_supabase, None)
