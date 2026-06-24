"""Tests for content_posts → WhatsApp Channel repost."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.content_channel_publisher import (
    format_content_post_message,
    publish_content_post_to_channel,
)


def test_format_content_post_message():
    text = format_content_post_message(
        {"title": "cv tip", "body": "Tailor your CV to each role."}
    )
    assert "*Cv Tip*" in text
    assert "Tailor your CV" in text
    assert "ZedApply" in text


@pytest.mark.asyncio
async def test_publish_content_post_to_channel_updates_row():
    post_id = "post-1"
    tables = {
        "content_posts": [
            {
                "id": post_id,
                "kind": "cv_tip",
                "title": "CV Tip",
                "body": "Keep it one page.",
                "platform": "internal",
                "metadata": {},
            }
        ]
    }

    class TableQuery:
        def __init__(self):
            self._action = None
            self._payload = None
            self._eq_col = None
            self._eq_val = None

        def select(self, *a, **kw):
            return self

        def eq(self, col, val):
            self._eq_col = col
            self._eq_val = val
            return self

        def update(self, data):
            self._action = "update"
            self._payload = data
            return self

        def limit(self, n):
            return self

        def execute(self):
            result = MagicMock()
            if self._action == "update":
                for row in tables["content_posts"]:
                    if row["id"] == self._eq_val:
                        row.update(self._payload)
                result.data = [tables["content_posts"][0]]
            else:
                result.data = tables["content_posts"]
            return result

    supabase = MagicMock()
    supabase.table.return_value = TableQuery()

    with patch(
        "app.services.content_channel_publisher.publish_text_to_channels",
        new_callable=AsyncMock,
        return_value={"whatsapp_channel": True},
    ), patch(
        "app.services.content_channel_publisher.get_settings"
    ) as mock_settings:
        mock_settings.return_value.whatsapp_channel_publish_enabled = True
        mock_settings.return_value.facebook_group_webhook_url = ""

        results = await publish_content_post_to_channel(supabase, post_id)

    assert results["whatsapp_channel"] is True
    row = tables["content_posts"][0]
    assert row["platform"] == "whatsapp_channel"
    assert row["metadata"].get("channel_published_at")
