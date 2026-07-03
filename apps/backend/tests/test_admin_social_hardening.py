"""Tests for the admin social hardening pass: review gate, batch repost,
Seedance duplicate-task guard, and integration kill switches."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.content_channel_publisher import (
    publish_content_post_to_channel,
    repost_unpublished_content_to_channel,
)
from tests.conftest import FakeSupabaseQuery


def _grant_admin(fake_supabase):
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(data=[{"id": "test-user-id", "role": "admin"}]),
    )


class TestReviewGate:
    @pytest.mark.asyncio
    async def test_publish_refuses_skipped_post(self):
        supabase = MagicMock()
        supabase.table.return_value = FakeSupabaseQuery(
            data=[
                {
                    "id": "post-1",
                    "kind": "cv_tip",
                    "title": "CV Tip",
                    "body": "Keep it short.",
                    "platform": "internal",
                    "metadata": {"review_status": "skipped"},
                }
            ]
        )
        with patch(
            "app.services.content_channel_publisher.publish_text_to_channels",
            new_callable=AsyncMock,
        ) as mock_publish, patch(
            "app.services.content_channel_publisher.get_settings"
        ) as mock_settings:
            mock_settings.return_value.whatsapp_channel_publish_enabled = True
            mock_settings.return_value.facebook_group_webhook_url = ""
            results = await publish_content_post_to_channel(supabase, "post-1")
        assert results == {}
        mock_publish.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_repost_skips_pending_and_skipped_rows(self):
        rows = [
            {"id": "a", "platform": "internal", "metadata": {"review_status": "pending"}},
            {"id": "b", "platform": "internal", "metadata": {"review_status": "skipped"}},
            {"id": "c", "platform": "internal", "metadata": {"review_status": "approved"}},
            {"id": "d", "platform": "internal", "metadata": {}},
        ]
        supabase = MagicMock()
        supabase.table.return_value = FakeSupabaseQuery(data=rows)
        with patch(
            "app.services.content_channel_publisher.publish_content_post_to_channel",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": True},
        ) as mock_publish, patch(
            "app.services.content_channel_publisher.get_settings"
        ) as mock_settings:
            mock_settings.return_value.whatsapp_channel_publish_enabled = True
            mock_settings.return_value.facebook_group_webhook_url = ""
            result = await repost_unpublished_content_to_channel(supabase)
        assert result == {"published": 2, "skipped": 2, "failed": 0}
        published_ids = {call.args[1] for call in mock_publish.await_args_list}
        assert published_ids == {"c", "d"}


class TestRepostEndpoint:
    @patch(
        "app.api.v1.admin_social.repost_unpublished_content_to_channel",
        new_callable=AsyncMock,
        return_value={"published": 3, "skipped": 1, "failed": 0},
    )
    def test_repost_channel(self, mock_repost, client, auth_headers, fake_supabase):
        _grant_admin(fake_supabase)
        resp = client.post(
            "/api/v1/admin/social/repost-channel?limit=10", headers=auth_headers
        )
        assert resp.status_code == 200
        assert resp.json() == {"published": 3, "skipped": 1, "failed": 0}
        assert mock_repost.await_args.kwargs["limit"] == 10

    def test_repost_requires_admin(self, client):
        resp = client.post("/api/v1/admin/social/repost-channel")
        assert resp.status_code in (401, 403)


class TestSeedanceDuplicateGuard:
    @patch("app.api.v1.admin_social.seedance_enabled", return_value=True)
    def test_generate_asset_409_when_task_pending(
        self, _enabled, client, auth_headers, fake_supabase
    ):
        _grant_admin(fake_supabase)
        fake_supabase.set_table(
            "content_posts",
            FakeSupabaseQuery(
                data=[
                    {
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
                ]
            ),
        )
        resp = client.post(
            "/api/v1/admin/social/content-posts/post-1/generate-asset",
            headers=auth_headers,
        )
        assert resp.status_code == 409
        assert "task-123" in resp.json()["detail"]

    @patch(
        "app.api.v1.admin_social.create_video_task",
        new_callable=AsyncMock,
        return_value={"task_id": "task-456", "status": "queued"},
    )
    @patch("app.api.v1.admin_social.seedance_enabled", return_value=True)
    def test_generate_asset_allows_retry_after_failure(
        self, _enabled, mock_create, client, auth_headers, fake_supabase
    ):
        _grant_admin(fake_supabase)
        fake_supabase.set_table(
            "content_posts",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "post-1",
                        "kind": "reel_script",
                        "platform": "internal",
                        "title": "Reel",
                        "body": "Hook line.",
                        "metadata": {
                            "seedance_task_id": "task-123",
                            "asset_status": "video_failed",
                        },
                        "created_at": "2026-07-03T08:00:00+00:00",
                    }
                ]
            ),
        )
        resp = client.post(
            "/api/v1/admin/social/content-posts/post-1/generate-asset",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["asset"]["task_id"] == "task-456"


class TestKillSwitches:
    def test_seedance_kill_switch_overrides_key(self):
        from app.services.seedance_api import seedance_enabled

        with patch("app.services.seedance_api.get_settings") as mock_settings:
            mock_settings.return_value.seedance_api_enabled = False
            mock_settings.return_value.seedance_api_key = "ark-key"
            assert seedance_enabled() is False
            mock_settings.return_value.seedance_api_enabled = True
            assert seedance_enabled() is True

    def test_canva_kill_switch_overrides_keys(self):
        from app.services.canva_api import canva_enabled

        with patch("app.services.canva_api.get_settings") as mock_settings:
            mock_settings.return_value.canva_api_enabled = False
            mock_settings.return_value.canva_api_token = "token"
            mock_settings.return_value.canva_brand_template_id = "tpl"
            assert canva_enabled() is False
            mock_settings.return_value.canva_api_enabled = True
            assert canva_enabled() is True
