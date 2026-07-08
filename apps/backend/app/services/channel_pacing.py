"""Channel-post pacing — keep the WhatsApp channel (and FB/IG) from bursting.

When a cron publishes a batch (e.g. eight deadline alerts at once), we don't
want eight posts hitting the WhatsApp channel in the same 30 seconds — that
reads as spam and gets channels muted. Two small gates:

- ``reserve_channel_slot`` returns the next allowed send time for a WhatsApp
  channel post: ``now`` if nothing recent, otherwise ``last_slot + gap``. Excess
  posts are scheduled into the future (the queue dispatcher only claims due
  rows), so they are *deferred, never dropped*. Returns ``None`` once the daily
  cap is hit.
- ``social_gate_ok`` is the Facebook/Instagram equivalent. Those have no queue,
  so we simply skip a post when the last one was too recent or the cap is hit —
  acceptable for burst de-duplication on low-volume channels.
"""
from __future__ import annotations

import logging
import random
from datetime import datetime, time, timedelta, timezone

from supabase import Client

logger = logging.getLogger(__name__)

_CHANNEL_PUBLISH = "channel_publish"
_SOCIAL_CHANNELS = ("facebook_page", "instagram")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _start_of_utc_day(now: datetime) -> datetime:
    return datetime.combine(now.date(), time.min, tzinfo=timezone.utc)


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def clamp_to_window(
    when: datetime,
    *,
    start_hour: int,
    end_hour: int,
    tz_offset_hours: int,
) -> datetime:
    """Push ``when`` into the local daytime posting window [start_hour, end_hour).

    Times before the window open jump to today's opening; times at/after the
    window close jump to tomorrow's opening. A non-positive window
    (``start_hour >= end_hour``) disables clamping so posts fire whenever they
    are due. All arithmetic is done in the local zone ``tz_offset_hours`` east
    of UTC, then converted back to the (UTC) input's tzinfo.
    """
    if start_hour >= end_hour:
        return when
    offset = timedelta(hours=tz_offset_hours)
    local = when + offset
    open_local = local.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    close_local = local.replace(hour=end_hour, minute=0, second=0, microsecond=0)
    if local < open_local:
        local = open_local
    elif local >= close_local:
        local = open_local + timedelta(days=1)
    else:
        return when
    return local - offset


def reserve_channel_slot(
    supabase: Client,
    *,
    gap_minutes: int = 20,
    daily_cap: int = 12,
    jitter_minutes: int = 10,
    window_start_hour: int = 0,
    window_end_hour: int = 0,
    tz_offset_hours: int = 0,
) -> datetime | None:
    """Next allowed WhatsApp-channel send time, or None if the daily cap is hit.

    Reservation is implicit: each new post is scheduled ``gap_minutes`` after the
    furthest-scheduled existing channel post, so sequential enqueues naturally
    stagger (now, +gap, +2·gap …). The result is clamped into the local daytime
    window [``window_start_hour``, ``window_end_hour``) so an overnight batch
    lands in business hours (default window disabled when start >= end).
    Best-effort — on any error, fall back to ``now`` so pacing never blocks.
    """
    now = _utcnow()

    def _window(dt: datetime) -> datetime:
        return clamp_to_window(
            dt,
            start_hour=window_start_hour,
            end_hour=window_end_hour,
            tz_offset_hours=tz_offset_hours,
        )

    try:
        start = _start_of_utc_day(now)
        res = (
            supabase.table("notification_queue")
            .select("next_attempt_at")
            .eq("message_type", _CHANNEL_PUBLISH)
            # Only rows that did or will deliver count toward the cap —
            # failed/dead-lettered rows must not eat the day's budget.
            .in_("status", ["pending", "processing", "sent"])
            .gte("next_attempt_at", start.isoformat())
            .execute()
        )
        rows = res.data if isinstance(res.data, list) else []
    except Exception:
        logger.warning("channel slot reservation query failed", exc_info=True)
        return now

    if len(rows) >= daily_cap:
        return None

    slots = [ts for ts in (_parse_ts(r.get("next_attempt_at")) for r in rows) if ts]
    if not slots:
        return _window(now)
    # Random extra delay so posts don't land at robotic exact intervals —
    # gap is the floor, gap+jitter the ceiling.
    jitter = timedelta(minutes=random.uniform(0, max(0, jitter_minutes)))
    candidate = max(slots) + timedelta(minutes=gap_minutes) + jitter
    return _window(candidate if candidate > now else now)


def social_gate_ok(
    supabase: Client,
    *,
    gap_minutes: int = 20,
    daily_cap: int = 12,
    window_start_hour: int = 0,
    window_end_hour: int = 0,
    tz_offset_hours: int = 0,
) -> bool:
    """True when a Facebook/Instagram post is allowed right now.

    Blocks when a social post was *attempted* within ``gap_minutes`` or the
    daily cap is reached. Counting attempts (not just successes) is deliberate:
    a broken integration whose every post fails would otherwise never throttle,
    and the 5-minute cron would hammer the Graph API until Meta rate-limits /
    spam-blocks the Page (code 368) — which is exactly what happened. Now a
    failing integration self-limits to one attempt per gap window. Posts outside
    the local daytime window [start, end) are also skipped (FB/IG have no queue,
    so the next in-window cron tick picks them up). Best-effort: on any query
    error, allow the post (fail open).
    """
    now = _utcnow()
    # Outside business hours: hold until the window reopens. clamp_to_window
    # returns `now` unchanged only when already inside the window.
    if clamp_to_window(
        now,
        start_hour=window_start_hour,
        end_hour=window_end_hour,
        tz_offset_hours=tz_offset_hours,
    ) != now:
        return False
    try:
        start = _start_of_utc_day(now)
        res = (
            supabase.table("channel_publish_log")
            .select("published_at")
            .in_("channel", list(_SOCIAL_CHANNELS))
            .gte("published_at", start.isoformat())
            .order("published_at", desc=True)
            .execute()
        )
        rows = res.data if isinstance(res.data, list) else []
    except Exception:
        logger.warning("social pacing gate query failed", exc_info=True)
        return True

    if len(rows) >= daily_cap:
        return False
    latest = _parse_ts(rows[0].get("published_at")) if rows else None
    if latest and (now - latest) < timedelta(minutes=gap_minutes):
        return False
    return True
