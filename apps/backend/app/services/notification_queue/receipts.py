"""Handle WAHA delivery receipts (message.ack webhooks)."""
from __future__ import annotations

import logging
from typing import Any

from supabase import Client

from app.services.notification_queue.constants import (
    RECEIPT_FAILED,
    WAHA_ACK_TO_RECEIPT,
)

logger = logging.getLogger(__name__)


def ack_to_receipt_status(ack: int | None) -> str | None:
    if ack is None:
        return None
    return WAHA_ACK_TO_RECEIPT.get(int(ack))


async def process_message_ack(
    supabase: Client,
    payload: dict[str, Any],
) -> dict[str, str]:
    """Update notification_receipts from a WAHA message.ack event."""
    waha_id = payload.get("id") or payload.get("messageId") or ""
    if not waha_id:
        return {"status": "ignored", "reason": "no_message_id"}

    ack = payload.get("ack")
    if ack is None and isinstance(payload.get("_data"), dict):
        ack = payload["_data"].get("ack")
    receipt_status = ack_to_receipt_status(ack if ack is not None else None)
    if not receipt_status:
        return {"status": "ignored", "reason": "unknown_ack"}

    queue_row = (
        supabase.table("notification_queue")
        .select("id, user_id")
        .eq("waha_message_id", waha_id)
        .limit(1)
        .execute()
    )
    queue_id = None
    user_id = None
    if queue_row.data:
        queue_id = queue_row.data[0]["id"]
        user_id = queue_row.data[0].get("user_id")

    supabase.table("notification_receipts").insert(
        {
            "queue_id": queue_id,
            "user_id": user_id,
            "waha_message_id": waha_id,
            "status": receipt_status,
            "raw_payload": payload,
        }
    ).execute()

    if receipt_status == RECEIPT_FAILED and queue_id:
        supabase.table("notification_queue").update(
            {"last_error": f"WAHA ack failed for {waha_id}"}
        ).eq("id", queue_id).execute()

    logger.info(
        "message ack recorded waha_id=%s status=%s queue_id=%s",
        waha_id[:16],
        receipt_status,
        queue_id,
    )
    return {"status": "recorded", "receipt": receipt_status, "waha_message_id": waha_id}
