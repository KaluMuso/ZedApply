"""Central pacing + per-day cap for 1:1 WhatsApp sends (one WAHA number).

Sending dozens of near-identical messages from a single number within minutes
is the main WhatsApp ban risk. Every 1:1 dispatch (queue drain, inline
``wait_for_queue_delivery``) goes through :func:`check_pacing`:

* ``whatsapp_send_min_gap_seconds`` - minimum gap between two 1:1 sends.
* ``whatsapp_daily_send_cap``       - max 1:1 sends per local day.

Transactional / user-initiated messages (OTP, replies to inbound commands,
ops alerts) bypass the gap and the cap *check* but still count toward the cap
because the cap is computed from sent rows. Channel posts and admin chats are
not 1:1 and are never paced here.

State is the ``notification_queue`` table (sent rows) plus an in-process
reservation so concurrent dispatches in one worker cannot slip through the
same gap. A value of 0 disables the respective limit.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.core.config import Settings, get_settings
from app.services.notification_queue.constants import CHANNEL_WHATSAPP_1TO1, STATUS_SENT

logger = logging.getLogger(__name__)

BYPASS_MESSAGE_TYPES = frozenset({"otp", "ops_alert", "unsubscribe_ack"})
BYPASS_MESSAGE_PREFIXES = ("webhook_",)  # replies to a user's inbound command

# Wall-clock epoch before which the next paced send must wait (in-process).
_next_allowed_epoch: float = 0.0


def reset_pacing_state() -> None:
    """Test helper: forget the in-process reservation."""
    global _next_allowed_epoch
    _next_allowed_epoch = 0.0


@dataclass(frozen=True)
class PacingDecision:
    allowed: bool
    reason: str = "ok"  # ok | min_gap | daily_cap
    retry_at: datetime | None = None
    wait_seconds: float = 0.0


def is_pacing_bypass(message_type: str | None) -> bool:
    mt = (message_type or "").strip().lower()
    return mt in BYPASS_MESSAGE_TYPES or mt.startswith(BYPASS_MESSAGE_PREFIXES)


def local_day_start(now: datetime, tz_offset_hours: int) -> datetime:
    """UTC instant of local midnight for the day containing ``now``."""
    local = now + timedelta(hours=tz_offset_hours)
    midnight_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight_local - timedelta(hours=tz_offset_hours)


def next_cap_reset(now: datetime, settings: Settings) -> datetime:
    """Tomorrow's digest-window opening (local) as a UTC instant.

    Deferred marketing is released at the start of the morning window, never
    at 00:05 (that would land inside users' quiet hours).
    """
    off = settings.channel_post_tz_offset_hours
    start = local_day_start(now, off) + timedelta(days=1)
    return start + timedelta(hours=max(0, settings.whatsapp_digest_window_start_hour))


async def sent_today(
    supabase: Client, now: datetime, tz_offset_hours: int
) -> tuple[int, datetime | None]:
    """(1:1 messages sent since local midnight, most recent sent_at)."""
    day_start = local_day_start(now, tz_offset_hours)
    res = (
        supabase.table("notification_queue")
        .select("sent_at", count="exact")
        .eq("channel", CHANNEL_WHATSAPP_1TO1)
        .eq("status", STATUS_SENT)
        .gte("sent_at", day_start.isoformat())
        .order("sent_at", desc=True)
        .limit(1)
        .execute()
    )
    count = res.count if isinstance(getattr(res, "count", None), int) else 0
    last: datetime | None = None
    rows: list[Any] = list(res.data or [])
    if rows and isinstance(rows[0], dict) and rows[0].get("sent_at"):
        try:
            last = datetime.fromisoformat(str(rows[0]["sent_at"]).replace("Z", "+00:00"))
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
        except ValueError:
            last = None
    return count, last


async def daily_send_budget(
    supabase: Client, settings: Settings | None = None, *, now: datetime | None = None
) -> int | None:
    """Remaining 1:1 sends today, or None when the cap is disabled."""
    cfg = settings or get_settings()
    cap = int(cfg.whatsapp_daily_send_cap or 0)
    if cap <= 0:
        return None
    try:
        count, _ = await sent_today(
            supabase, now or datetime.now(timezone.utc), cfg.channel_post_tz_offset_hours
        )
    except Exception:
        logger.warning("send budget lookup failed - assuming cap not reached", exc_info=True)
        return cap
    return max(0, cap - count)


class SendBudget:
    """Per-run counter so bulk loops stop enqueuing once the day's cap is gone."""

    def __init__(self, remaining: int | None):
        self.remaining = remaining

    @classmethod
    async def create(cls, supabase: Client, settings: Settings | None = None) -> "SendBudget":
        return cls(await daily_send_budget(supabase, settings))

    @property
    def exhausted(self) -> bool:
        return self.remaining is not None and self.remaining <= 0

    def take(self) -> bool:
        """Reserve one send. False when the day's cap is already used up."""
        if self.remaining is None:
            return True
        if self.remaining <= 0:
            return False
        self.remaining -= 1
        return True


async def check_pacing(
    supabase: Client,
    row: dict[str, Any],
    settings: Settings | None = None,
    *,
    now: datetime | None = None,
) -> PacingDecision:
    """Decide whether this queue row may be sent now. Reserves the gap if so."""
    global _next_allowed_epoch
    if row.get("channel") != CHANNEL_WHATSAPP_1TO1:
        return PacingDecision(True)

    cfg = settings or get_settings()
    gap = max(0, int(cfg.whatsapp_send_min_gap_seconds or 0))
    cap = max(0, int(cfg.whatsapp_daily_send_cap or 0))
    bypass = is_pacing_bypass(row.get("message_type"))
    now = now or datetime.now(timezone.utc)
    now_epoch = now.timestamp()

    if gap == 0 and cap == 0:
        return PacingDecision(True)

    if bypass:
        # Never delayed, but it is a send: keep later paced sends away from it.
        if gap:
            _next_allowed_epoch = max(_next_allowed_epoch, now_epoch + gap)
        return PacingDecision(True, "bypass")

    count = 0
    last: datetime | None = None
    try:
        count, last = await sent_today(supabase, now, cfg.channel_post_tz_offset_hours)
    except Exception:
        logger.warning("pacing lookup failed - using in-process gap only", exc_info=True)

    if cap and count >= cap:
        retry_at = next_cap_reset(now, cfg)
        return PacingDecision(
            False, "daily_cap", retry_at, max(0.0, retry_at.timestamp() - now_epoch)
        )

    if gap:
        next_ok = _next_allowed_epoch
        if last is not None:
            next_ok = max(next_ok, last.timestamp() + gap)
        if now_epoch < next_ok:
            return PacingDecision(
                False,
                "min_gap",
                datetime.fromtimestamp(next_ok, tz=timezone.utc),
                next_ok - now_epoch,
            )
        _next_allowed_epoch = now_epoch + gap
    return PacingDecision(True)


def monotonic() -> float:  # indirection so tests can fake the drain clock
    return time.monotonic()
