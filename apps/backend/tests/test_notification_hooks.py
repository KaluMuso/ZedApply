"""Tests for notification_queue post-send hooks."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.services.notification_queue.hooks import run_post_send_hooks
from tests.conftest import FakeSupabaseQuery


@pytest.mark.asyncio
async def test_channel_publish_log_hook(fake_supabase):
    fake_supabase.set_table("channel_publish_log", FakeSupabaseQuery(data=[]))
    row = {
        "id": "q-1",
        "metadata": {
            "post_send": {
                "type": "channel_publish_log",
                "payload": {
                    "channel": "whatsapp_channel",
                    "publish_kind": "retention",
                    "success": True,
                    "payload_preview": "retention_3d|2026-06-24",
                },
            }
        },
    }
    await run_post_send_hooks(fake_supabase, row)
    table = fake_supabase.table("channel_publish_log")
    assert len(table._data) == 1


@pytest.mark.asyncio
async def test_no_hook_is_noop(fake_supabase):
    await run_post_send_hooks(fake_supabase, {"id": "q-2", "metadata": {}})
