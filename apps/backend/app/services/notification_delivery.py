"""Notification dead-letter logging after delivery retries exhaust."""
from __future__ import annotations

import logging
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)


def record_notification_failure(
    supabase: Client,
    *,
    channel: str,
    error_message: str,
    attempts: int = 3,
    user_id: str | None = None,
    destination: str | None = None,
    payload_preview: str | None = None,
) -> None:
    """Best-effort insert into notification_failures (migration 144)."""
    row: dict[str, Any] = {
        "channel": channel,
        "error_message": (error_message or "unknown")[:2000],
        "attempts": max(1, attempts),
    }
    if user_id:
        row["user_id"] = user_id
    if destination:
        row["destination"] = destination[:320]
    if payload_preview:
        row["payload_preview"] = payload_preview[:500]
    try:
        supabase.table("notification_failures").insert(row).execute()
    except Exception:
        logger.warning(
            "notification_failures insert failed channel=%s user=%s",
            channel,
            user_id,
            exc_info=True,
        )
