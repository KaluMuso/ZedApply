"""Tests for content_posts → WhatsApp Channel repost."""
from unittest.mock import AsyncMock, patch

import pytest

from app.services.content_channel_publisher import (
    format_content_post_message,
    publish_content_post_to_channel,
)
from tests.fakes_content_posts import FakeContentPostsClient


def test_format_content_post_message():
    text = format_content_post_message(
        {"title": "cv tip", "body": "Tailor your CV to each role."}
    )
    assert "*Cv Tip*" in text
    assert "Tailor your CV" in text
    assert "ZedApply" in text


@pytest.mark.asyncio
async def test_publish_content_post_to_channel_updates_row():
    row = {
        "id": "post-1",
        "kind": "cv_tip",
        "title": "CV Tip",
        "body": "Keep it one page.",
        "platform": "internal",
        "metadata": {},
    }
    supabase = FakeContentPostsClient([row])

    with patch(
        "app.services.content_channel_publisher.publish_text_to_channels",
        new_callable=AsyncMock,
        return_value={"whatsapp_channel": True},
    ), patch(
        "app.services.content_channel_publisher.get_settings"
    ) as mock_settings:
        mock_settings.return_value.whatsapp_channel_publish_enabled = True
        mock_settings.return_value.facebook_group_webhook_url = ""

        results = await publish_content_post_to_channel(supabase, "post-1")

    assert results["whatsapp_channel"] is True
    assert row["platform"] == "whatsapp_channel"
    assert row["metadata"].get("channel_published_at")
