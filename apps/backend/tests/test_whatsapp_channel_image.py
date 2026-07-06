"""WhatsApp channel image posting: the queue dispatches an image when the row
carries metadata.image_url, and the channel publisher threads the card URL
through to the queue."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.notification_queue.processor import dispatch_queue_item
from tests.conftest import FakeSupabaseQuery


def _row(metadata: dict) -> dict:
    return {
        "id": "q-img",
        "status": "pending",
        "destination": "12345@newsletter",
        "body": "New role at Zanaco",
        "channel": "whatsapp_channel",
        "message_type": "channel_publish",
        "attempt_count": 0,
        "max_attempts": 7,
        "user_id": None,
        "metadata": metadata,
    }


@pytest.mark.asyncio
@patch("app.services.notification_queue.processor.waha_send_image", new_callable=AsyncMock)
@patch("app.services.notification_queue.processor.waha_send_text", new_callable=AsyncMock)
@patch(
    "app.services.whatsapp.ensure_session_started",
    new_callable=AsyncMock,
    return_value=True,
)
async def test_dispatch_sends_image_when_metadata_has_url(
    _session, mock_text, mock_image, fake_supabase
):
    mock_image.return_value = {"id": "waha-img-1"}
    fake_supabase.set_table(
        "notification_queue",
        FakeSupabaseQuery(data=[_row({"image_url": "https://cdn/social-cards/x.png"})]),
    )
    fake_supabase.set_table("notification_attempts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("notification_receipts", FakeSupabaseQuery(data=[]))

    result = await dispatch_queue_item(fake_supabase, "q-img")

    assert result["status"] == "sent"
    mock_image.assert_awaited_once()
    assert mock_image.await_args.kwargs["image_url"].endswith(".png")
    assert mock_image.await_args.kwargs["caption"] == "New role at Zanaco"
    mock_text.assert_not_awaited()


@pytest.mark.asyncio
@patch("app.services.notification_queue.processor.waha_send_image", new_callable=AsyncMock)
@patch("app.services.notification_queue.processor.waha_send_text", new_callable=AsyncMock)
@patch(
    "app.services.whatsapp.ensure_session_started",
    new_callable=AsyncMock,
    return_value=True,
)
async def test_dispatch_sends_text_without_image_url(
    _session, mock_text, mock_image, fake_supabase
):
    mock_text.return_value = {"id": "waha-txt-1"}
    fake_supabase.set_table("notification_queue", FakeSupabaseQuery(data=[_row({})]))
    fake_supabase.set_table("notification_attempts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("notification_receipts", FakeSupabaseQuery(data=[]))

    result = await dispatch_queue_item(fake_supabase, "q-img")

    assert result["status"] == "sent"
    mock_text.assert_awaited_once()
    mock_image.assert_not_awaited()


@pytest.mark.asyncio
@patch("app.services.notification_queue.processor.waha_send_image", new_callable=AsyncMock)
@patch("app.services.notification_queue.processor.waha_send_text", new_callable=AsyncMock)
@patch(
    "app.services.whatsapp.ensure_session_started",
    new_callable=AsyncMock,
    return_value=True,
)
async def test_dispatch_falls_back_to_text_when_image_send_fails(
    _session, mock_text, mock_image, fake_supabase
):
    """WAHA Core rejects media sends (422) — the caption must go out as text."""
    mock_image.side_effect = RuntimeError("422 Unprocessable Entity for /api/sendImage")
    mock_text.return_value = {"id": "waha-fallback-1"}
    fake_supabase.set_table(
        "notification_queue",
        FakeSupabaseQuery(data=[_row({"image_url": "https://cdn/social-cards/x.png"})]),
    )
    fake_supabase.set_table("notification_attempts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("notification_receipts", FakeSupabaseQuery(data=[]))

    result = await dispatch_queue_item(fake_supabase, "q-img")

    assert result["status"] == "sent"
    mock_image.assert_awaited_once()
    mock_text.assert_awaited_once()
    assert mock_text.await_args.kwargs["text"] == "New role at Zanaco"


@pytest.mark.asyncio
async def test_send_channel_message_enqueues_image_metadata():
    from datetime import datetime, timezone

    from app.services import whatsapp_channel as wc

    settings = MagicMock()
    settings.waha_api_url = "https://waha"
    settings.channel_post_min_gap_minutes = 20
    settings.channel_post_daily_cap = 12
    with patch.object(wc, "get_settings", return_value=settings), patch.object(
        wc, "get_supabase", return_value=MagicMock()
    ), patch.object(
        wc, "reserve_channel_slot", return_value=datetime.now(timezone.utc)
    ), patch.object(
        wc, "enqueue_notification", new_callable=AsyncMock, return_value="q-1"
    ) as mock_enq, patch.object(
        wc, "wait_for_queue_delivery", new_callable=AsyncMock, return_value={"status": "sent"}
    ):
        await wc.send_whatsapp_channel_message(
            "12345", "caption", image_url="https://cdn/x.png"
        )
    assert mock_enq.await_args.kwargs["metadata"] == {"image_url": "https://cdn/x.png"}
    assert mock_enq.await_args.kwargs["send_after"] is not None


@pytest.mark.asyncio
async def test_publish_sends_wa_image_when_enabled():
    from app.services import channel_publisher as cp

    settings = MagicMock()
    settings.whatsapp_channel_publish_enabled = True
    settings.whatsapp_publish_channel_id = "12345"
    settings.whatsapp_channel_image_enabled = True
    settings.facebook_group_webhook_url = ""
    with patch.object(cp, "get_settings", return_value=settings), patch.object(
        cp, "send_whatsapp_channel_message", new_callable=AsyncMock
    ) as mock_send, patch.object(
        cp, "facebook_enabled", return_value=False
    ), patch.object(cp, "instagram_enabled", return_value=False), patch.object(
        cp, "record_automation_success"
    ):
        await cp.publish_text_to_channels(
            MagicMock(), "text", image_url="https://cdn/card.png"
        )
    assert mock_send.await_args.kwargs["image_url"] == "https://cdn/card.png"
