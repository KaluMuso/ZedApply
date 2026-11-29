"""Admin WhatsApp alerts for operational queues (review backlog, etc.)."""
from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.core.config import Settings, get_settings
from app.core.deps import get_supabase
from app.schemas.db_enums import CacheType, validate_cache_type
from app.services.notification_queue.enqueue import admin_chat_id_from_settings, enqueue_notification
from app.services.notification_queue.processor import dispatch_queue_item

logger = logging.getLogger(__name__)

REVIEW_QUEUE_THRESHOLDS: tuple[int, ...] = (10, 25, 50, 100)
REVIEW_QUEUE_CACHE_KEY = "admin_alerts:review_queue_last_count"
REVIEW_JOBS_ADMIN_URL = "https://www.zedapply.com/admin/review-jobs"


def threshold_for_review_count(count: int) -> Optional[int]:
    """Highest crossed threshold, or None when count is below 10."""
    if count < REVIEW_QUEUE_THRESHOLDS[0]:
        return None
    crossed = REVIEW_QUEUE_THRESHOLDS[0]
    for value in REVIEW_QUEUE_THRESHOLDS:
        if count >= value:
            crossed = value
    return crossed


def _format_alert_timestamp(iso_value: str | None) -> str:
    if not iso_value:
        return "never"
    try:
        parsed = datetime.fromisoformat(iso_value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso_value


def build_review_queue_alert_message(
    *,
    current_count: int,
    previous_alert_at: str | None,
    previous_alert_count: int | None,
) -> str:
    lines = [
        "ZedApply Admin Alert",
        f"Review queue has {current_count} jobs needing attention.",
        f"Visit: {REVIEW_JOBS_ADMIN_URL}",
    ]
    if previous_alert_at or previous_alert_count is not None:
        prev_count = previous_alert_count if previous_alert_count is not None else "?"
        lines.append(
            "Last alert: "
            f"{_format_alert_timestamp(previous_alert_at)} ({prev_count} jobs)"
        )
    return "\n".join(lines)


_background_dispatches: set[asyncio.Task] = set()


async def send_admin_whatsapp(
    text: str,
    settings: Settings | None = None,
    *,
    idempotency_key: str | None = None,
) -> dict:
    """Queue a plain-text admin alert and return immediately (never blocks).

    Delivery happens in a background task and, failing that, by the queue
    drain cron — an HTTP request must never wait on WAHA.
    """
    cfg = settings or get_settings()
    if not cfg.waha_api_url:
        raise RuntimeError("WAHA_API_URL is not configured")

    admin_chat = admin_chat_id_from_settings(cfg)
    if not admin_chat:
        logger.warning("admin WhatsApp alert skipped: ADMIN_ALERT_PHONE is not set")
        return {"queued": False, "queue_id": None}
    supabase = get_supabase()
    queue_id = await enqueue_notification(
        supabase,
        body=text,
        message_type="admin_alert",
        admin_chat_id=admin_chat,
        priority=90,
        idempotency_key=idempotency_key,
    )
    task = asyncio.create_task(_dispatch_quietly(supabase, queue_id))
    _background_dispatches.add(task)
    task.add_done_callback(_background_dispatches.discard)
    return {"queued": True, "queue_id": queue_id}


async def _dispatch_quietly(supabase, queue_id: str) -> None:
    try:
        await dispatch_queue_item(supabase, queue_id)
    except Exception:
        logger.warning("admin alert background dispatch failed", exc_info=True)


def load_alert_state(supabase, key: str) -> dict[str, Any]:
    try:
        rows = (
            supabase.table("ai_cache")
            .select("result")
            .eq("cache_key", key)
            .limit(1)
            .execute()
        )
        if rows.data:
            result = rows.data[0].get("result")
            if isinstance(result, dict):
                return result
    except Exception:
        logger.warning("admin_alerts: failed to read ai_cache state", exc_info=True)
    return {}


def save_alert_state(supabase, key: str, state: dict[str, Any]) -> None:
    payload = {
        "cache_key": key,
        "cache_type": validate_cache_type(CacheType.admin_alert.value),
        "input_hash": hashlib.sha256(key.encode()).hexdigest(),
        "result": state,
        "model": "system",
    }
    try:
        existing = (
            supabase.table("ai_cache")
            .select("id")
            .eq("cache_key", key)
            .limit(1)
            .execute()
        )
        if existing.data:
            supabase.table("ai_cache").update({"result": state}).eq(
                "cache_key", key
            ).execute()
        else:
            supabase.table("ai_cache").insert(payload).execute()
    except Exception:
        logger.warning("admin_alerts: failed to persist ai_cache state", exc_info=True)


def _load_review_queue_state(supabase) -> dict[str, Any]:
    return load_alert_state(supabase, REVIEW_QUEUE_CACHE_KEY)


def _save_review_queue_state(supabase, state: dict[str, Any]) -> None:
    save_alert_state(supabase, REVIEW_QUEUE_CACHE_KEY, state)


async def count_review_required_jobs(supabase) -> int:
    res = (
        supabase.table("jobs")
        .select("id", count="exact")
        .eq("is_review_required", True)
        .execute()
    )
    return int(res.count or 0)


ALERT_THROTTLE_HOURS = 24


def _throttled(last_alert_at: str | None, last_count: int | None, count: int) -> bool:
    """Suppress a repeat alert inside 24h unless the count moved materially."""
    if not last_alert_at:
        return False
    try:
        prior = datetime.fromisoformat(str(last_alert_at).replace("Z", "+00:00"))
        if prior.tzinfo is None:
            prior = prior.replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    if datetime.now(timezone.utc) - prior >= timedelta(hours=ALERT_THROTTLE_HOURS):
        return False
    if last_count is None:
        return True
    return abs(count - int(last_count)) < max(10, int(last_count * 0.25))


async def check_review_queue_and_alert(
    supabase,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Count review backlog and WhatsApp-alert admin when a new threshold is crossed."""
    cfg = settings or get_settings()
    count = await count_review_required_jobs(supabase)
    current_threshold = threshold_for_review_count(count)
    prior = _load_review_queue_state(supabase)
    last_threshold = prior.get("last_threshold")
    last_alert_at = prior.get("last_alert_at")
    last_alert_count = prior.get("last_alert_count")

    base = {
        "review_count": count,
        "current_threshold": current_threshold,
        "last_threshold": last_threshold,
        "alerts_enabled": cfg.enable_admin_whatsapp_alerts,
    }

    if current_threshold is None:
        return {**base, "alerted": False, "reason": "below_threshold"}

    if last_threshold is not None and current_threshold <= last_threshold:
        return {**base, "alerted": False, "reason": "already_alerted_for_threshold"}

    if not cfg.enable_admin_whatsapp_alerts:
        return {**base, "alerted": False, "reason": "disabled"}

    if _throttled(last_alert_at, last_alert_count, count):
        return {**base, "alerted": False, "reason": "throttled"}

    message = build_review_queue_alert_message(
        current_count=count,
        previous_alert_at=last_alert_at,
        previous_alert_count=last_alert_count,
    )
    # Enqueue only — never wait for WAHA inside the cron HTTP request.
    await send_admin_whatsapp(
        message,
        cfg,
        idempotency_key=f"review_queue:{current_threshold}:{datetime.now(timezone.utc):%Y%m%d}",
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    _save_review_queue_state(
        supabase,
        {
            "last_threshold": current_threshold,
            "last_alert_at": now_iso,
            "last_alert_count": count,
        },
    )
    return {
        **base,
        "alerted": True,
        "reason": "threshold_crossed",
        "threshold_alerted": current_threshold,
    }
