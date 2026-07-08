"""WAHA WhatsApp Channel publishing (@newsletter) via notification queue."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.core.config import get_settings
from app.core.deps import get_supabase
from app.services.channel_pacing import reserve_channel_slot
from app.services.notification_queue.enqueue import enqueue_notification
from app.services.notification_queue.processor import wait_for_queue_delivery

logger = logging.getLogger(__name__)


def normalize_channel_chat_id(channel_id: str) -> str:
    """Ensure chatId ends with @newsletter."""
    raw = (channel_id or "").strip()
    if not raw:
        return ""
    if raw.endswith("@newsletter"):
        return raw
    return f"{raw}@newsletter"


async def send_whatsapp_channel_message(
    channel_id: str, text: str, image_url: str | None = None
) -> dict:
    """Publish to a WhatsApp Channel via the central notification queue.

    When ``image_url`` is set, the queue dispatches a WAHA image message with
    ``text`` as the caption (the branded job/countdown card); otherwise text.
    """
    settings = get_settings()
    chat_id = normalize_channel_chat_id(channel_id)
    if not chat_id:
        raise ValueError("whatsapp_publish_channel_id not configured")
    if not settings.waha_api_url:
        raise ValueError("WAHA_API_URL not configured")

    supabase = get_supabase()
    slot = reserve_channel_slot(
        supabase,
        gap_minutes=settings.channel_post_min_gap_minutes,
        daily_cap=settings.channel_post_daily_cap,
        jitter_minutes=settings.channel_post_jitter_minutes,
        window_start_hour=settings.channel_post_window_start_hour,
        window_end_hour=settings.channel_post_window_end_hour,
        tz_offset_hours=settings.channel_post_tz_offset_hours,
    )
    if slot is None:
        logger.info(
            "channel post skipped: daily cap (%s) reached",
            settings.channel_post_daily_cap,
        )
        return {"status": "skipped", "reason": "daily_cap"}
    queue_id = await enqueue_notification(
        supabase,
        channel_id=chat_id,
        body=text,
        message_type="channel_publish",
        priority=40,
        metadata={"image_url": image_url} if image_url else None,
        send_after=slot,
    )
    # A slot in the future is handled by the dispatcher when it comes due — don't
    # block the caller for up to a minute waiting on a deferred send.
    if slot - datetime.now(timezone.utc) > timedelta(seconds=5):
        return {"status": "scheduled", "scheduled_for": slot.isoformat(), "queue_id": queue_id}
    return await wait_for_queue_delivery(supabase, queue_id, timeout_seconds=60.0)


async def list_owned_channels() -> list[dict]:
    """List channels where session user is OWNER/ADMIN (WAHA GET /channels)."""
    settings = get_settings()
    if not settings.waha_api_url:
        return []
    session = settings.waha_session_name or "default"
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{settings.waha_api_url.rstrip('/')}/api/{session}/channels",
            params={"role": "OWNER"},
            headers={"X-Api-Key": settings.waha_api_key},
            timeout=15.0,
        )
        if response.status_code >= 400:
            logger.warning("list_owned_channels HTTP %s", response.status_code)
            return []
        data = response.json()
        return data if isinstance(data, list) else []
