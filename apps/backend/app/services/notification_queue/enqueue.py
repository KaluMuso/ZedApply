"""Enqueue outbound WhatsApp notifications."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from supabase import Client

from app.services.notification_queue.constants import (
    CHANNEL_WHATSAPP_1TO1,
    CHANNEL_WHATSAPP_ADMIN,
    CHANNEL_WHATSAPP_CHANNEL,
    MAX_QUEUE_ATTEMPTS,
    STATUS_PENDING,
)

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from app.core.config import Settings


def admin_chat_id_from_settings(settings: "Settings") -> str | None:
    """E.164 admin phone → WAHA chatId (@c.us). None when ADMIN_ALERT_PHONE is unset."""
    phone = (settings.admin_alert_phone or "").strip()
    if not phone:
        return None
    digits = phone.lstrip("+").replace(" ", "")
    return f"{digits}@c.us"


def phone_to_chat_id(phone: str) -> str:
    return phone.replace("+", "").replace(" ", "") + "@c.us"


def build_destination(
    *,
    phone: str | None = None,
    channel_id: str | None = None,
    admin_chat_id: str | None = None,
) -> tuple[str, str]:
    """Return (channel, destination) for the queue row."""
    if admin_chat_id:
        return CHANNEL_WHATSAPP_ADMIN, admin_chat_id
    if channel_id:
        raw = channel_id.strip()
        dest = raw if raw.endswith("@newsletter") else f"{raw}@newsletter"
        return CHANNEL_WHATSAPP_CHANNEL, dest
    if phone:
        return CHANNEL_WHATSAPP_1TO1, phone_to_chat_id(phone)
    raise ValueError("phone, channel_id, or admin_chat_id required")


async def enqueue_notification(
    supabase: Client,
    *,
    body: str,
    message_type: str,
    phone: str | None = None,
    channel_id: str | None = None,
    admin_chat_id: str | None = None,
    user_id: str | None = None,
    priority: int = 0,
    idempotency_key: str | None = None,
    metadata: dict[str, Any] | None = None,
    send_after: datetime | None = None,
) -> str:
    """Insert a pending notification. Returns queue row id.

    ``send_after`` defers first delivery until that time (the dispatcher only
    claims rows whose ``next_attempt_at`` is due) — used by channel-post pacing
    to space bursts out. Defaults to now (immediate).
    """
    channel, destination = build_destination(
        phone=phone,
        channel_id=channel_id,
        admin_chat_id=admin_chat_id,
    )
    now = datetime.now(timezone.utc).isoformat()
    next_attempt_at = send_after.isoformat() if send_after else now
    row: dict[str, Any] = {
        "channel": channel,
        "destination": destination,
        "message_type": message_type,
        "body": body,
        "metadata": metadata or {},
        "status": STATUS_PENDING,
        "priority": priority,
        "max_attempts": MAX_QUEUE_ATTEMPTS,
        "next_attempt_at": next_attempt_at,
        "updated_at": now,
    }
    if user_id:
        row["user_id"] = user_id
    if idempotency_key:
        row["idempotency_key"] = idempotency_key

    if idempotency_key:
        existing = (
            supabase.table("notification_queue")
            .select("id, status")
            .eq("idempotency_key", idempotency_key)
            .limit(1)
            .execute()
        )
        if existing.data:
            return existing.data[0]["id"]

    result = supabase.table("notification_queue").insert(row).execute()
    queue_id = result.data[0]["id"]
    logger.info(
        "notification enqueued id=%s type=%s channel=%s",
        queue_id,
        message_type,
        channel,
    )
    return queue_id
