"""Engagement polls for the WhatsApp channel.

Queue a batch of polls, spread them across several days at fuzzed times inside
the daytime posting window, and send the due ones via WAHA sendPoll. WhatsApp
renders polls with live vote counts, so they lift channel engagement without a
job/graphic to attach. Kept deliberately small: pure slot math (testable,
injectable RNG) + two DB helpers.
"""
from __future__ import annotations

import logging
import random
from datetime import datetime, time, timedelta, timezone
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.notification_queue.waha_client import waha_send_poll

logger = logging.getLogger(__name__)

# WhatsApp poll bounds.
_MIN_OPTIONS = 2
_MAX_OPTIONS = 12


class PollValidationError(ValueError):
    """Raised when a poll's question/options are unusable."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_options(options: list[str] | None) -> list[str]:
    """Trim, drop blanks/dupes (case-insensitive), enforce the 2..12 bound."""
    seen: set[str] = set()
    out: list[str] = []
    for opt in options or []:
        s = str(opt or "").strip()
        key = s.lower()
        if s and key not in seen:
            seen.add(key)
            out.append(s[:100])
    if not (_MIN_OPTIONS <= len(out) <= _MAX_OPTIONS):
        raise PollValidationError(
            f"A poll needs {_MIN_OPTIONS}-{_MAX_OPTIONS} distinct options (got {len(out)})."
        )
    return out


def compute_poll_slots(
    count: int,
    *,
    over_days: int,
    now: datetime,
    window_start_hour: int,
    window_end_hour: int,
    tz_offset_hours: int,
    rng: random.Random,
) -> list[datetime]:
    """`count` fuzzed send times spread across `over_days`, each inside the
    local daytime window [start, end). Deterministic for a given `rng`.

    Poll i is assigned to day ``floor(i * over_days / count)`` so the batch
    fans out in order; the time-of-day is uniform-random within the window.
    Any slot that lands in the past is pushed one day forward.
    """
    over_days = max(1, over_days)
    start_hour = max(0, min(23, window_start_hour))
    end_hour = max(start_hour + 1, min(24, window_end_hour))
    window_seconds = (end_hour - start_hour) * 3600
    offset = timedelta(hours=tz_offset_hours)
    local_today = (now + offset).date()

    slots: list[datetime] = []
    for i in range(max(0, count)):
        day_index = (i * over_days) // count if count else 0
        day = local_today + timedelta(days=day_index)
        open_local = datetime.combine(
            day, time(hour=start_hour), tzinfo=timezone.utc
        )
        local_dt = open_local + timedelta(seconds=rng.uniform(0, window_seconds))
        candidate = local_dt - offset  # back to UTC
        if candidate <= now:
            candidate += timedelta(days=1)
        slots.append(candidate)
    slots.sort()
    return slots


def schedule_polls(
    supabase: Client,
    polls: list[dict[str, Any]],
    *,
    over_days: int = 5,
    now: datetime | None = None,
    rng: random.Random | None = None,
) -> list[dict[str, Any]]:
    """Validate + insert a batch of polls with fuzzed scheduled_for times.

    Each poll dict: {question, options: [...], multiple_answers?: bool}.
    Returns the inserted rows. Raises PollValidationError on a bad poll.
    """
    now = now or _utcnow()
    rng = rng or random.Random()
    s = get_settings()

    prepared: list[dict[str, Any]] = []
    for p in polls:
        question = str(p.get("question") or "").strip()
        if not question:
            raise PollValidationError("Poll question is required.")
        prepared.append(
            {
                "question": question[:300],
                "options": normalize_options(p.get("options")),
                "multiple_answers": bool(p.get("multiple_answers")),
            }
        )

    slots = compute_poll_slots(
        len(prepared),
        over_days=over_days,
        now=now,
        window_start_hour=s.channel_post_window_start_hour,
        window_end_hour=s.channel_post_window_end_hour,
        tz_offset_hours=s.channel_post_tz_offset_hours,
        rng=rng,
    )
    rows = [
        {**p, "scheduled_for": slot.isoformat(), "status": "scheduled"}
        for p, slot in zip(prepared, slots)
    ]
    res = supabase.table("channel_polls").insert(rows).execute()
    return res.data if isinstance(res.data, list) else []


async def send_due_polls(
    supabase: Client, *, now: datetime | None = None, limit: int = 5
) -> dict[str, Any]:
    """Send scheduled polls whose time has arrived; mark sent/failed.

    Gated on the same channel config as job posts. Best-effort per poll — one
    WAHA failure marks that row failed and moves on.
    """
    s = get_settings()
    if not (s.whatsapp_channel_publish_enabled and s.whatsapp_publish_channel_id):
        return {"sent": 0, "failed": 0, "reason": "channel_disabled"}

    now = now or _utcnow()
    try:
        due = (
            supabase.table("channel_polls")
            .select("*")
            .eq("status", "scheduled")
            .lte("scheduled_for", now.isoformat())
            .order("scheduled_for")
            .limit(limit)
            .execute()
        )
        rows = due.data if isinstance(due.data, list) else []
    except Exception:
        logger.warning("due-polls query failed", exc_info=True)
        return {"sent": 0, "failed": 0, "reason": "query_failed"}

    sent = 0
    failed = 0
    for row in rows:
        try:
            resp = await waha_send_poll(
                chat_id=s.whatsapp_publish_channel_id,
                question=row["question"],
                options=row.get("options") or [],
                multiple_answers=bool(row.get("multiple_answers")),
            )
            supabase.table("channel_polls").update(
                {
                    "status": "sent",
                    "sent_at": _utcnow().isoformat(),
                    "waha_message_id": str(resp.get("id") or "")[:200] or None,
                    "last_error": None,
                }
            ).eq("id", row["id"]).execute()
            sent += 1
        except Exception as exc:
            logger.warning("poll send failed id=%s: %s", row.get("id"), exc)
            supabase.table("channel_polls").update(
                {"status": "failed", "last_error": str(exc)[:300]}
            ).eq("id", row["id"]).execute()
            failed += 1

    return {"sent": sent, "failed": failed}
