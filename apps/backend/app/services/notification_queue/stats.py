"""Admin dashboard stats for WhatsApp notification queue."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.services.notification_queue.constants import (
    STATUS_DEAD_LETTER,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
)
from app.services.notification_queue.health_monitor import get_latest_waha_health


def _today_start_utc() -> str:
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.isoformat()


async def get_whatsapp_dashboard_stats(supabase: Client) -> dict[str, Any]:
    """Aggregate queue metrics for admin dashboard."""
    today = _today_start_utc()
    sent_today = (
        supabase.table("notification_queue")
        .select("id", count="exact")
        .eq("status", STATUS_SENT)
        .gte("sent_at", today)
        .execute()
    )
    pending = (
        supabase.table("notification_queue")
        .select("id", count="exact")
        .eq("status", STATUS_PENDING)
        .execute()
    )
    retry_queue = (
        supabase.table("notification_queue")
        .select("id", count="exact")
        .eq("status", STATUS_FAILED)
        .execute()
    )
    dead_letters = (
        supabase.table("notification_dead_letters")
        .select("id", count="exact")
        .execute()
    )
    receipts = (
        supabase.table("notification_receipts")
        .select("status")
        .gte("recorded_at", today)
        .execute()
    )
    receipt_rows = receipts.data or []
    delivered = sum(1 for r in receipt_rows if r.get("status") in ("delivered", "read"))
    failed_receipts = sum(1 for r in receipt_rows if r.get("status") == "failed")
    sent_receipts = sum(1 for r in receipt_rows if r.get("status") == "sent")
    total_receipts = len(receipt_rows)
    delivery_rate = round((delivered / total_receipts) * 100, 1) if total_receipts else None
    failure_rate = round((failed_receipts / total_receipts) * 100, 1) if total_receipts else None

    health = await get_latest_waha_health(supabase)
    recent_dead = (
        supabase.table("notification_dead_letters")
        .select("id, message_type, destination, last_error, moved_at")
        .order("moved_at", desc=True)
        .limit(10)
        .execute()
    )
    recent_retry = (
        supabase.table("notification_queue")
        .select("id, message_type, destination, attempt_count, next_attempt_at, last_error")
        .eq("status", STATUS_FAILED)
        .order("next_attempt_at")
        .limit(10)
        .execute()
    )

    return {
        "sent_today": int(sent_today.count or 0),
        "pending_count": int(pending.count or 0),
        "retry_queue_count": int(retry_queue.count or 0),
        "dead_letter_count": int(dead_letters.count or 0),
        "delivery_rate_pct": delivery_rate,
        "failure_rate_pct": failure_rate,
        "receipts_today": {
            "sent": sent_receipts,
            "delivered": delivered,
            "failed": failed_receipts,
            "total": total_receipts,
        },
        "waha_health": health,
        "recent_dead_letters": recent_dead.data or [],
        "recent_retry_queue": recent_retry.data or [],
    }
