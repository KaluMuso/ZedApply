"""Regression test: a failed Seedance task must not brick video generation.

Before this fix, asset-status only persisted metadata when a video_url
appeared, so a terminally failed ARK task left asset_status stuck at
'video_generating' and the generate-asset duplicate guard 409'd forever.
"""
from unittest.mock import AsyncMock, patch

from tests.conftest import FakeSupabaseQuery


class RecordingQuery(FakeSupabaseQuery):
    """FakeSupabaseQuery that captures update() payloads and applies them."""

    def __init__(self, data=None):
        super().__init__(data=data)
        self.updates = []

    def update(self, payload):
        self.updates.append(payload)
        if self._data:
            self._data[0].update(payload)
        return self


def _grant_admin(fake_supabase):
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(data=[{"id": "test-user-id", "role": "admin"}]),
    )


def _post_row():
    return {
        "id": "post-1",
        "kind": "reel_script",
        "platform": "internal",
        "title": "Reel",
        "body": "Hook line.",
        "metadata": {
            "seedance_task_id": "task-123",
            "asset_status": "video_generating",
        },
        "created_at": "2026-07-03T08:00:00+00:00",
    }


@patch(
    "app.api.v1.admin_social.get_video_task",
    new_callable=AsyncMock,
    return_value={"task_id": "task-123", "status": "failed", "video_url": None},
)
@patch("app.api.v1.admin_social.seedance_enabled", return_value=True)
def test_failed_task_persists_video_failed(
    _enabled, _get_task, client, auth_headers, fake_supabase
):
    _grant_admin(fake_supabase)
    posts = RecordingQuery(data=[_post_row()])
    fake_supabase.set_table("content_posts", posts)

    resp = client.get(
        "/api/v1/admin/social/content-posts/post-1/asset-status",
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["asset"]["status"] == "failed"
    # Persisted merge-only (metadata RPC), not a whole-column overwrite.
    assert fake_supabase.metadata_merges, "failed task status must be persisted"
    assert posts._data[0]["metadata"]["asset_status"] == "video_failed"
    assert posts._data[0]["metadata"]["seedance_task_error"] == "failed"


@patch(
    "app.api.v1.admin_social.create_video_task",
    new_callable=AsyncMock,
    return_value={"task_id": "task-456", "status": "queued"},
)
@patch(
    "app.api.v1.admin_social.get_video_task",
    new_callable=AsyncMock,
    return_value={"task_id": "task-123", "status": "failed", "video_url": None},
)
@patch("app.api.v1.admin_social.seedance_enabled", return_value=True)
def test_regeneration_unblocked_after_failed_poll(
    _enabled, _get_task, mock_create, client, auth_headers, fake_supabase
):
    """Full deadlock scenario: poll failed task, then regenerate succeeds."""
    _grant_admin(fake_supabase)
    posts = RecordingQuery(data=[_post_row()])
    fake_supabase.set_table("content_posts", posts)

    poll = client.get(
        "/api/v1/admin/social/content-posts/post-1/asset-status",
        headers=auth_headers,
    )
    assert poll.status_code == 200

    retry = client.post(
        "/api/v1/admin/social/content-posts/post-1/generate-asset",
        headers=auth_headers,
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["asset"]["task_id"] == "task-456"
    mock_create.assert_awaited_once()


@patch(
    "app.api.v1.admin_social.get_video_task",
    new_callable=AsyncMock,
    return_value={"task_id": "task-123", "status": "running", "video_url": None},
)
@patch("app.api.v1.admin_social.seedance_enabled", return_value=True)
def test_running_task_not_marked_failed(
    _enabled, _get_task, client, auth_headers, fake_supabase
):
    _grant_admin(fake_supabase)
    posts = RecordingQuery(data=[_post_row()])
    fake_supabase.set_table("content_posts", posts)

    resp = client.get(
        "/api/v1/admin/social/content-posts/post-1/asset-status",
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert posts.updates == []
    assert fake_supabase.metadata_merges == []
