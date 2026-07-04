"""Approving a job out of the review queue posts it to the channel once.

The inline post at ingest is skipped while is_review_required is true, so the
approval path must (re-)trigger the channel publish — deduped so re-approval
can't repost.
"""
from unittest.mock import AsyncMock, patch

from tests.conftest import FakeSupabaseQuery


def _base_job() -> dict:
    return {
        "id": "job-approve-1",
        "apply_url": None,
        "apply_email": None,
        "contact_phone": None,
        "closing_date": None,
        "review_reason": "thin_content",
        "title": "Registered Nurse",
        "company": "Ministry of Health",
        "description": "A" * 400,
        "location": "Lusaka",
        "source_url": "https://src.example",
        "employment_type": "full_time",
        "salary_min": None,
        "salary_max": None,
        "is_active": False,
    }


def test_approval_schedules_channel_publish(client, admin_headers, fake_supabase):
    fake_supabase.set_table(
        "users", FakeSupabaseQuery([{"id": "admin-user-id", "role": "admin"}])
    )
    fake_supabase.set_table("jobs", FakeSupabaseQuery(_base_job()))

    with patch(
        "app.services.channel_publisher.publish_job_to_channels", new_callable=AsyncMock
    ) as mock_pub, patch(
        "app.services.channel_publisher._already_published",
        new_callable=AsyncMock,
        return_value=False,
    ):
        resp = client.patch(
            "/api/v1/admin/review-jobs/job-approve-1",
            json={
                "apply_url": "https://apply.example.com/nurse",
                "closing_date": "2026-12-31",
            },
            headers=admin_headers,
        )

    assert resp.status_code == 200
    assert resp.json()["is_active"] is True
    mock_pub.assert_called_once()
    assert mock_pub.call_args.args[1] == "job-approve-1"


def test_no_publish_when_still_incomplete(client, admin_headers, fake_supabase):
    fake_supabase.set_table(
        "users", FakeSupabaseQuery([{"id": "admin-user-id", "role": "admin"}])
    )
    fake_supabase.set_table("jobs", FakeSupabaseQuery(_base_job()))

    with patch(
        "app.services.channel_publisher.publish_job_to_channels", new_callable=AsyncMock
    ) as mock_pub, patch(
        "app.services.channel_publisher._already_published",
        new_callable=AsyncMock,
        return_value=False,
    ):
        # Only a location edit — still no apply path/deadline, stays in review.
        resp = client.patch(
            "/api/v1/admin/review-jobs/job-approve-1",
            json={"location": "Ndola"},
            headers=admin_headers,
        )

    assert resp.status_code == 200
    assert resp.json()["is_active"] is False
    mock_pub.assert_not_called()
