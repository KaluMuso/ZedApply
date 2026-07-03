"""Concurrency hardening tests for the content_posts publish path.

Covers the two PR #419 bug-review findings:
1. TOCTOU double-publish — the platform compare-and-swap claim must let
   exactly one of two racing publishers through, and release the claim
   when publishing fails so retries stay possible.
2. Metadata read-modify-write key loss — all metadata writes are merge-only
   (RPC jsonb ||, with a read-merge-write fallback when the RPC is missing).
"""
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from app.services.content_channel_publisher import publish_content_post_to_channel
from app.services.content_post_metadata import merge_content_post_metadata
from tests.fakes_content_posts import FakeContentPostsClient


def _row(**overrides):
    row = {
        "id": "post-1",
        "kind": "cv_tip",
        "title": "CV Tip",
        "body": "Keep it one page.",
        "platform": "internal",
        "metadata": {},
    }
    row.update(overrides)
    return row


def _patch_env(publish_mock):
    settings = patch("app.services.content_channel_publisher.get_settings")
    publish = patch(
        "app.services.content_channel_publisher.publish_text_to_channels",
        publish_mock,
    )
    return settings, publish


class TestPublishClaim:
    @pytest.mark.asyncio
    async def test_toctou_racers_publish_exactly_once(self):
        """Both racers read the row pre-claim (stale select); only the CAS
        winner may publish — the loser's conditional update matches no row."""
        row = _row()
        supabase = FakeContentPostsClient([row], stale_select=True)
        publish = AsyncMock(return_value={"whatsapp_channel": True})
        settings, publish_patch = _patch_env(publish)
        with settings as mock_settings, publish_patch:
            mock_settings.return_value.whatsapp_channel_publish_enabled = True
            mock_settings.return_value.facebook_group_webhook_url = ""
            first = await publish_content_post_to_channel(supabase, "post-1")
            second = await publish_content_post_to_channel(supabase, "post-1")
        assert first == {"whatsapp_channel": True}
        assert second == {}
        publish.assert_awaited_once()
        assert row["platform"] == "whatsapp_channel"
        assert row["metadata"]["channel_published_at"]
        assert row["metadata"]["channel_publish_results"] == {"whatsapp_channel": True}

    @pytest.mark.asyncio
    async def test_publish_exception_releases_claim(self):
        row = _row()
        supabase = FakeContentPostsClient([row])
        publish = AsyncMock(side_effect=RuntimeError("waha down"))
        settings, publish_patch = _patch_env(publish)
        with settings as mock_settings, publish_patch:
            mock_settings.return_value.whatsapp_channel_publish_enabled = True
            mock_settings.return_value.facebook_group_webhook_url = ""
            result = await publish_content_post_to_channel(supabase, "post-1")
        assert result == {}
        assert row["platform"] == "internal", "claim must be released for retry"
        assert "channel_published_at" not in row["metadata"]

    @pytest.mark.asyncio
    async def test_all_channels_false_releases_claim(self):
        row = _row()
        supabase = FakeContentPostsClient([row])
        publish = AsyncMock(return_value={"whatsapp_channel": False})
        settings, publish_patch = _patch_env(publish)
        with settings as mock_settings, publish_patch:
            mock_settings.return_value.whatsapp_channel_publish_enabled = True
            mock_settings.return_value.facebook_group_webhook_url = ""
            result = await publish_content_post_to_channel(supabase, "post-1")
        assert result == {"whatsapp_channel": False}
        assert row["platform"] == "internal"
        assert "channel_published_at" not in row["metadata"]

    @pytest.mark.asyncio
    async def test_retry_succeeds_after_released_claim(self):
        row = _row()
        supabase = FakeContentPostsClient([row])
        publish = AsyncMock(
            side_effect=[RuntimeError("waha down"), {"whatsapp_channel": True}]
        )
        settings, publish_patch = _patch_env(publish)
        with settings as mock_settings, publish_patch:
            mock_settings.return_value.whatsapp_channel_publish_enabled = True
            mock_settings.return_value.facebook_group_webhook_url = ""
            assert await publish_content_post_to_channel(supabase, "post-1") == {}
            retry = await publish_content_post_to_channel(supabase, "post-1")
        assert retry == {"whatsapp_channel": True}
        assert row["platform"] == "whatsapp_channel"

    @pytest.mark.asyncio
    async def test_publish_does_not_clobber_concurrent_metadata(self):
        """A key written by another endpoint mid-publish must survive the
        publisher's metadata finalize (merge-only, not overwrite)."""
        row = _row(metadata={"seedance_task_id": "task-99"})
        supabase = FakeContentPostsClient([row])
        publish = AsyncMock(return_value={"whatsapp_channel": True})
        settings, publish_patch = _patch_env(publish)
        with settings as mock_settings, publish_patch:
            mock_settings.return_value.whatsapp_channel_publish_enabled = True
            mock_settings.return_value.facebook_group_webhook_url = ""
            await publish_content_post_to_channel(supabase, "post-1")
        assert row["metadata"]["seedance_task_id"] == "task-99"
        assert row["metadata"]["channel_published_at"]


class TestMergeMetadataHelper:
    def test_uses_rpc_not_column_overwrite(self):
        supabase = MagicMock()
        merge_content_post_metadata(supabase, "post-1", {"review_status": "approved"})
        assert supabase.rpc.call_args == call(
            "merge_content_post_metadata",
            {"p_post_id": "post-1", "p_patch": {"review_status": "approved"}},
        )
        supabase.table.assert_not_called()

    def test_empty_patch_is_noop(self):
        supabase = MagicMock()
        merge_content_post_metadata(supabase, "post-1", {})
        supabase.rpc.assert_not_called()
        supabase.table.assert_not_called()

    def test_fallback_rereads_and_merges_when_rpc_missing(self):
        """RPC not deployed → re-read current metadata and merge the patch
        into it, preserving keys written by concurrent writers."""
        supabase = MagicMock()
        supabase.rpc.side_effect = Exception("function does not exist")
        query = supabase.table.return_value
        chain = query.select.return_value.eq.return_value.limit.return_value
        chain.execute.return_value.data = [
            {"metadata": {"seedance_task_id": "task-99"}}
        ]
        merge_content_post_metadata(supabase, "post-1", {"review_status": "approved"})
        written = query.update.call_args.args[0]["metadata"]
        assert written == {
            "seedance_task_id": "task-99",
            "review_status": "approved",
        }


class TestEndpointsMergeOnly:
    """The admin endpoints must patch only their own keys via the merge RPC."""

    def _grant_admin(self, fake_supabase):
        from tests.conftest import FakeSupabaseQuery

        fake_supabase.set_table(
            "users",
            FakeSupabaseQuery(data=[{"id": "test-user-id", "role": "admin"}]),
        )

    def _set_post(self, fake_supabase, metadata):
        from tests.conftest import FakeSupabaseQuery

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
                        "metadata": metadata,
                        "created_at": "2026-07-03T08:00:00+00:00",
                    }
                ]
            ),
        )

    def test_review_patch_preserves_asset_keys(
        self, client, auth_headers, fake_supabase
    ):
        self._grant_admin(fake_supabase)
        self._set_post(fake_supabase, {"seedance_task_id": "task-99"})
        resp = client.patch(
            "/api/v1/admin/social/content-posts/post-1",
            json={"review_status": "approved"},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        (merge,) = fake_supabase.metadata_merges
        assert set(merge["p_patch"]) == {"review_status", "reviewed_at"}
        row = fake_supabase.table("content_posts")._data[0]
        assert row["metadata"]["seedance_task_id"] == "task-99"
        assert row["metadata"]["review_status"] == "approved"

    @patch(
        "app.api.v1.admin_social.create_video_task",
        new_callable=AsyncMock,
        return_value={"task_id": "task-456", "status": "queued"},
    )
    @patch("app.api.v1.admin_social.seedance_enabled", return_value=True)
    def test_generate_asset_preserves_review_keys(
        self, _enabled, _create, client, auth_headers, fake_supabase
    ):
        self._grant_admin(fake_supabase)
        self._set_post(fake_supabase, {"review_status": "approved"})
        resp = client.post(
            "/api/v1/admin/social/content-posts/post-1/generate-asset",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        (merge,) = fake_supabase.metadata_merges
        assert set(merge["p_patch"]) == {"seedance_task_id", "asset_status"}
        row = fake_supabase.table("content_posts")._data[0]
        assert row["metadata"]["review_status"] == "approved"
        assert row["metadata"]["seedance_task_id"] == "task-456"
