"""Queue state transitions: idempotent dead-lettering and no-attempt deferral."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.notification_delivery import record_notification_failure
from app.services.notification_queue.constants import STATUS_DEAD_LETTER, STATUS_FAILED
from app.services.notification_queue.session_gate import (
    UNAVAILABLE_RETRY_SECONDS,
    alert_session_down_once,
)

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _is_duplicate_key_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "23505" in text or "duplicate key" in text


async def _move_to_dead_letter(supabase: Client, row: dict[str, Any], error: str) -> None:
    """Idempotent: a second call for the same queue_id only re-syncs queue status."""
    queue_id = row["id"]
    existing = (
        supabase.table("notification_dead_letters")
        .select("queue_id")
        .eq("queue_id", queue_id)
        .limit(1)
        .execute()
    )
    newly_dead = not existing.data
    if newly_dead:
        try:
            supabase.table("notification_dead_letters").insert(
                {
                    "queue_id": queue_id,
                    "user_id": row.get("user_id"),
                    "channel": row["channel"],
                    "destination": row["destination"],
                    "message_type": row["message_type"],
                    "body": row["body"],
                    "metadata": row.get("metadata") or {},
                    "last_error": error[:2000],
                    "attempts": max(int(row.get("attempt_count") or 0), 1),
                }
            ).execute()
        except Exception as exc:
            if not _is_duplicate_key_error(exc):
                raise
            newly_dead = False  # lost a race; the other writer owns the record
    supabase.table("notification_queue").update(
        {
            "status": STATUS_DEAD_LETTER,
            "last_error": error[:2000],
            "updated_at": _iso(_utcnow()),
        }
    ).eq("id", queue_id).execute()
    if not newly_dead:
        return
    record_notification_failure(
        supabase,
        channel=row["channel"],
        error_message=error,
        attempts=row.get("attempt_count", 0),
        user_id=row.get("user_id"),
        destination=row.get("destination"),
        payload_preview=(row.get("body") or "")[:500],
    )


def _is_session_error(exc: Exception) -> bool:
    """WAHA 422 whose body says the session is not usable (not a bad payload)."""
    resp = getattr(exc, "response", None)
    if resp is None or getattr(resp, "status_code", None) not in (422, 409):
        return False
    text = str(exc).lower()
    return "session" in text and any(
        k in text for k in ("status", "working", "stopped", "scan_qr", "failed", "not ready")
    )


async def _defer_unavailable(
    supabase: Client, queue_id: str, row: dict[str, Any], reason: str
) -> dict[str, Any]:
    """Keep the item retryable without consuming an attempt."""
    next_at = _utcnow() + timedelta(seconds=UNAVAILABLE_RETRY_SECONDS)
    supabase.table("notification_queue").update(
        {
            "status": STATUS_FAILED,
            "next_attempt_at": _iso(next_at),
            "last_error": reason[:2000],
            "updated_at": _iso(_utcnow()),
        }
    ).eq("id", queue_id).execute()
    try:
        await alert_session_down_once(supabase, get_settings(), reason)
    except Exception:
        logger.warning("session-down alert failed", exc_info=True)
    return {
        "status": "waha_unavailable",
        "queue_id": queue_id,
        "next_attempt_at": _iso(next_at),
        "error": reason,
    }
