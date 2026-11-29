"""Process notification_queue rows and dispatch via WAHA."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.lib.delivery_retry import is_retryable_delivery_error
from app.services.notification_queue.constants import (
    RETRY_DELAYS_SECONDS,
    RECEIPT_SENT,
    STATUS_DEAD_LETTER,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSING,
    STATUS_SENT,
)
from app.services.notification_queue.delivery_state import (
    _defer_unavailable,
    _is_session_error,
    _move_to_dead_letter,
)
from app.core.config import get_settings
from app.services.notification_queue.pacing import check_pacing, monotonic
from app.services.notification_queue.session_gate import (
    check_session_ready,
    invalidate_session_cache,
)
from app.services.notification_queue.waha_client import waha_send_image, waha_send_text

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _next_retry_at(attempt_count: int) -> datetime:
    """attempt_count is 1-based after a failed attempt."""
    idx = min(max(attempt_count - 1, 0), len(RETRY_DELAYS_SECONDS) - 1)
    delay = RETRY_DELAYS_SECONDS[idx]
    return _utcnow() + timedelta(seconds=delay)


def _extract_waha_message_id(response: dict[str, Any]) -> str | None:
    for key in ("id", "messageId", "_data", "key"):
        val = response.get(key)
        if isinstance(val, str) and val:
            return val
        if isinstance(val, dict):
            inner = val.get("id") or val.get("id", {}).get("id")
            if isinstance(inner, str) and inner:
                return inner
    return None


async def _record_attempt(
    supabase: Client,
    *,
    queue_id: str,
    attempt_number: int,
    status: str,
    error_message: str | None = None,
    waha_response: dict | None = None,
) -> None:
    supabase.table("notification_attempts").insert(
        {
            "queue_id": queue_id,
            "attempt_number": attempt_number,
            "status": status,
            "error_message": (error_message or "")[:2000] or None,
            "waha_response": waha_response,
        }
    ).execute()


async def _record_receipt(
    supabase: Client,
    *,
    queue_id: str,
    user_id: str | None,
    waha_message_id: str,
    status: str,
    raw_payload: dict | None = None,
) -> None:
    supabase.table("notification_receipts").insert(
        {
            "queue_id": queue_id,
            "user_id": user_id,
            "waha_message_id": waha_message_id,
            "status": status,
            "raw_payload": raw_payload,
        }
    ).execute()


STATUS_PROCESSING_STALE_SECONDS = 300


async def _claim_queue_item(supabase: Client, queue_id: str) -> dict[str, Any] | None:
    """Atomically claim a pending/failed row for dispatch."""
    now = _utcnow()
    claim = (
        supabase.table("notification_queue")
        .update({"status": STATUS_PROCESSING, "updated_at": _iso(now)})
        .eq("id", queue_id)
        .in_("status", [STATUS_PENDING, STATUS_FAILED])
        .execute()
    )
    if claim.data:
        return claim.data[0]
    return None


async def dispatch_queue_item(supabase: Client, queue_id: str) -> dict[str, Any]:
    """Dispatch a single queue item. Idempotent for already-sent rows."""
    fetch = (
        supabase.table("notification_queue")
        .select("*")
        .eq("id", queue_id)
        .limit(1)
        .execute()
    )
    if not fetch.data:
        return {"status": "not_found", "queue_id": queue_id}
    row = fetch.data[0]
    if row["status"] == STATUS_SENT:
        return {"status": "already_sent", "queue_id": queue_id}
    if row["status"] == STATUS_DEAD_LETTER:
        return {"status": "dead_letter", "queue_id": queue_id}
    if row["status"] == STATUS_PROCESSING:
        updated = row.get("updated_at")
        if updated:
            try:
                updated_at = datetime.fromisoformat(str(updated).replace("Z", "+00:00"))
                age = (_utcnow() - updated_at).total_seconds()
                if age < STATUS_PROCESSING_STALE_SECONDS:
                    return {"status": "in_flight", "queue_id": queue_id}
            except ValueError:
                pass

    if int(row.get("attempt_count") or 0) >= int(row.get("max_attempts") or 7):
        # Exhausted but never dead-lettered (e.g. crash between steps): finish
        # the move instead of re-sending, so it can never loop.
        await _move_to_dead_letter(
            supabase, row, row.get("last_error") or "max attempts exhausted"
        )
        return {"status": "dead_letter", "queue_id": queue_id}

    # Session gate: do not burn attempts while WhatsApp is not linked.
    ready, reason = await check_session_ready()
    if not ready:
        return await _defer_unavailable(supabase, queue_id, row, reason)

    # Central pacing: min gap + per-day cap for 1:1 sends (OTP bypasses).
    decision = await check_pacing(supabase, row)
    if not decision.allowed:
        retry_at = decision.retry_at or _utcnow()
        supabase.table("notification_queue").update(
            {
                "next_attempt_at": _iso(retry_at),
                "last_error": f"paced:{decision.reason}",
                "updated_at": _iso(_utcnow()),
            }
        ).eq("id", queue_id).execute()
        return {
            "status": "paced" if decision.reason == "min_gap" else "capped",
            "queue_id": queue_id,
            "reason": decision.reason,
            "wait_seconds": decision.wait_seconds,
            "next_attempt_at": _iso(retry_at),
        }

    claimed = await _claim_queue_item(supabase, queue_id)
    if not claimed:
        refetch = (
            supabase.table("notification_queue")
            .select("status")
            .eq("id", queue_id)
            .limit(1)
            .execute()
        )
        if refetch.data:
            status = refetch.data[0]["status"]
            if status == STATUS_SENT:
                return {"status": "already_sent", "queue_id": queue_id}
            if status == STATUS_DEAD_LETTER:
                return {"status": "dead_letter", "queue_id": queue_id}
            if status == STATUS_PROCESSING:
                return {"status": "in_flight", "queue_id": queue_id}
        return {"status": "claim_failed", "queue_id": queue_id}
    row = claimed

    attempt_number = int(row.get("attempt_count") or 0) + 1
    # The SEND is wrapped on its own — a bookkeeping error AFTER a successful
    # send must never fall into the failure handler (that would reschedule and
    # re-send the message, or false dead-letter it).
    try:
        image_url = (row.get("metadata") or {}).get("image_url")
        if image_url:
            # Image message with the body as the caption (job/countdown card).
            try:
                response = await waha_send_image(
                    chat_id=row["destination"],
                    image_url=str(image_url),
                    caption=row["body"],
                )
            except Exception:
                # WAHA Core (free tier) rejects media sends with 422 — the
                # caption still carries the full post, so deliver it as text
                # instead of dead-lettering. If text also fails, the outer
                # handler applies normal retry semantics.
                logger.warning(
                    "image send failed queue_id=%s — falling back to text",
                    queue_id,
                    exc_info=True,
                )
                response = await waha_send_text(
                    chat_id=row["destination"],
                    text=row["body"],
                )
        else:
            response = await waha_send_text(
                chat_id=row["destination"],
                text=row["body"],
            )
    except Exception as exc:
        error = str(exc)
        if _is_session_error(exc):
            # Session dropped between the gate check and the send: not the
            # message's fault, so no attempt is consumed.
            invalidate_session_cache()
            return await _defer_unavailable(supabase, queue_id, row, error)
        retryable = is_retryable_delivery_error(exc)
        await _record_attempt(
            supabase,
            queue_id=queue_id,
            attempt_number=attempt_number,
            status="failure",
            error_message=error,
        )
        max_attempts = int(row.get("max_attempts") or 7)
        if attempt_number >= max_attempts or not retryable:
            await _move_to_dead_letter(supabase, {**row, "attempt_count": attempt_number}, error)
            return {"status": "dead_letter", "queue_id": queue_id, "error": error}

        next_at = _next_retry_at(attempt_number)
        supabase.table("notification_queue").update(
            {
                "status": STATUS_FAILED,
                "attempt_count": attempt_number,
                "next_attempt_at": _iso(next_at),
                "last_error": error[:2000],
                "updated_at": _iso(_utcnow()),
            }
        ).eq("id", queue_id).execute()
        return {
            "status": "retry_scheduled",
            "queue_id": queue_id,
            "attempt": attempt_number,
            "next_attempt_at": _iso(next_at),
            "error": error,
        }

    # Delivered. Mark SENT first, then record attempt/receipt best-effort —
    # neither bookkeeping step can reclassify a delivered message.
    waha_id = _extract_waha_message_id(response) or f"queue:{queue_id}"
    sent_at = _iso(_utcnow())
    try:
        supabase.table("notification_queue").update(
            {
                "status": STATUS_SENT,
                "attempt_count": attempt_number,
                "waha_message_id": waha_id,
                "sent_at": sent_at,
                "last_error": None,
                "updated_at": sent_at,
            }
        ).eq("id", queue_id).execute()
    except Exception:
        logger.warning(
            "queue mark-sent failed id=%s (message WAS delivered)", queue_id,
            exc_info=True,
        )
    try:
        await _record_attempt(
            supabase,
            queue_id=queue_id,
            attempt_number=attempt_number,
            status="success",
            waha_response=response,
        )
        await _record_receipt(
            supabase,
            queue_id=queue_id,
            user_id=row.get("user_id"),
            waha_message_id=waha_id,
            status=RECEIPT_SENT,
            raw_payload=response,
        )
    except Exception:
        logger.warning(
            "queue attempt/receipt record failed id=%s (message WAS delivered)",
            queue_id, exc_info=True,
        )
    return {"status": "sent", "queue_id": queue_id, "waha_message_id": waha_id}


async def process_pending_notifications(
    supabase: Client,
    *,
    limit: int = 50,
) -> dict[str, int]:
    """Drain due queue items. Returns counts by outcome."""
    now = _utcnow()
    now_iso = _iso(now)
    stale_cutoff = _iso(now - timedelta(seconds=STATUS_PROCESSING_STALE_SECONDS))
    pending = (
        supabase.table("notification_queue")
        .select("id")
        .in_("status", [STATUS_PENDING, STATUS_FAILED])
        .lte("next_attempt_at", now_iso)
        .order("priority", desc=True)
        .order("next_attempt_at")
        .limit(limit)
        .execute()
    )
    stale_processing = (
        supabase.table("notification_queue")
        .select("id")
        .eq("status", STATUS_PROCESSING)
        .lt("updated_at", stale_cutoff)
        .order("updated_at")
        .limit(max(0, limit - len(pending.data or [])))
        .execute()
    )
    stale_ids = [item["id"] for item in (stale_processing.data or [])]
    if stale_ids:
        # A worker crashed mid-dispatch and left these stuck in 'processing'.
        # _claim_queue_item only re-claims pending/failed rows, so flip them
        # back to 'failed' (due now) — otherwise they are never re-sent
        # (silent message loss for OTP / payment / digest traffic).
        supabase.table("notification_queue").update(
            {
                "status": STATUS_FAILED,
                "next_attempt_at": now_iso,
                "updated_at": now_iso,
            }
        ).in_("id", stale_ids).execute()
    queue_ids = [item["id"] for item in (pending.data or [])]
    queue_ids.extend(sid for sid in stale_ids if sid not in queue_ids)
    counts = {"sent": 0, "retry_scheduled": 0, "dead_letter": 0, "errors": 0}
    budget_end = monotonic() + max(
        0, int(get_settings().whatsapp_drain_time_budget_seconds or 0)
    )
    for queue_id in queue_ids:
        try:
            result = await dispatch_queue_item(supabase, queue_id)
            if result.get("status") == "paced":
                # Wait out the min gap inside this drain call when it fits the
                # time budget; otherwise leave the row for the next drain tick.
                wait = float(result.get("wait_seconds") or 0)
                if monotonic() + wait <= budget_end:
                    await asyncio.sleep(wait + 0.05)
                    result = await dispatch_queue_item(supabase, queue_id)
            status = result.get("status", "errors")
            if status in counts:
                counts[status] += 1
            elif status in (
                "already_sent", "in_flight", "claim_failed", "not_found",
                "paced", "capped",
            ):
                pass
            else:
                counts["errors"] += 1
        except Exception:
            logger.exception("dispatch_queue_item failed id=%s", queue_id)
            counts["errors"] += 1
    return counts


async def wait_for_queue_delivery(
    supabase: Client,
    queue_id: str,
    *,
    timeout_seconds: float = 45.0,
    poll_interval: float = 0.5,
) -> dict[str, Any]:
    """Block until queue item is sent or dead-lettered (for OTP / sync paths)."""
    deadline = _utcnow() + timedelta(seconds=timeout_seconds)
    while _utcnow() < deadline:
        row = (
            supabase.table("notification_queue")
            .select("status, waha_message_id, last_error")
            .eq("id", queue_id)
            .limit(1)
            .execute()
        )
        if not row.data:
            raise RuntimeError(f"queue item {queue_id} not found")
        status = row.data[0]["status"]
        if status == STATUS_SENT:
            return {
                "id": row.data[0].get("waha_message_id"),
                "queue_id": queue_id,
                "status": "sent",
            }
        if status == STATUS_DEAD_LETTER:
            raise RuntimeError(row.data[0].get("last_error") or "delivery failed")
        if status in (STATUS_PENDING, STATUS_FAILED):
            result = await dispatch_queue_item(supabase, queue_id)
            outcome = result.get("status")
            if outcome == "paced":
                # Inline callers wait out the (short) gap instead of spinning.
                await asyncio.sleep(min(float(result.get("wait_seconds") or 1), 25.0))
                continue
            if outcome == "capped":
                raise RuntimeError("daily WhatsApp send cap reached - message deferred")
            if outcome in ("retry_scheduled", "waha_unavailable", "dead_letter"):
                # Retry is scheduled by the queue; never spin on a failing item.
                raise RuntimeError(result.get("error") or "delivery failed")
        await asyncio.sleep(poll_interval)
    raise TimeoutError(f"queue delivery timed out after {timeout_seconds}s")
