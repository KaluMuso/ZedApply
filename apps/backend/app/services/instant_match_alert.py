"""Instant WhatsApp alert for ONE strong new match.

Complements (never replaces) the daily digest:

* paid tiers only, WhatsApp preferred channel, verified, not STOPped, not
  muted, outside the user's quiet hours (all via eligible_for_whatsapp_marketing)
* score >= ``instant_match_alert_min_score`` (default 75)
* at most ``instant_match_alert_max_per_day`` per user per local day (default 1)
* queued (paced by the central dispatcher) and skipped when the day's WhatsApp
  cap is used up
* the job is recorded in user_notifications so the next digest never repeats it
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.daily_digest import (
    _delivery_phone,
    _display_name,
    _fetch_sent_job_ids,
    record_digest_notifications,
)
from app.services.notification_channels import eligible_for_whatsapp_marketing
from app.services.notification_queue.pacing import daily_send_budget, local_day_start
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

MESSAGE_TYPE = "instant_match_alert"
# user_notifications.channel is CHECK-constrained; reuse the auto-match channel
# so _fetch_sent_job_ids (cross-channel) keeps the digest from repeating a job.
DEDUP_CHANNEL = "whatsapp_auto_match"

_USER_FIELDS = (
    "id, phone, whatsapp_number, whatsapp_verified, whatsapp_alerts, full_name, "
    "subscription_tier, preferred_notification_channel, alert_frequency, "
    "quiet_hours_start, quiet_hours_end, display_timezone"
)


def format_instant_alert(name: str, title: str, company: str, score: float, url: str) -> str:
    return (
        f"🎯 Hi {name}, new strong match: *{title}* at {company} "
        f"({round(score)}% match).\n{url}\n\nReply STOP to opt out of alerts."
    )


async def notify_instant_whatsapp_alert(
    user_id: str,
    job_ids: list[str],
    supabase: Client,
    *,
    now: datetime | None = None,
) -> bool:
    """Queue the alert if every rule passes. Returns True when queued. Never raises."""
    try:
        return await _notify(user_id, job_ids, supabase, now or datetime.now(timezone.utc))
    except Exception:
        logger.warning("instant match alert failed user=%s", user_id, exc_info=True)
        return False


async def _notify(user_id: str, job_ids: list[str], supabase: Client, now: datetime) -> bool:
    cfg = get_settings()
    per_day = int(cfg.instant_match_alert_max_per_day or 0)
    if not cfg.instant_match_alert_enabled or per_day <= 0:
        return False
    unique_ids = list(dict.fromkeys(str(j) for j in job_ids if j))
    if not unique_ids:
        return False

    res = supabase.table("users").select(_USER_FIELDS).eq("id", user_id).limit(1).execute()
    user: dict[str, Any] = (res.data or [None])[0] or {}
    phone = _delivery_phone(user)
    if not user or not phone or not eligible_for_whatsapp_marketing(user, now):
        return False

    day_start = local_day_start(now, cfg.channel_post_tz_offset_hours)
    today = (
        supabase.table("notification_queue")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .eq("message_type", MESSAGE_TYPE)
        .gte("created_at", day_start.isoformat())
        .limit(1)
        .execute()
    )
    if int(today.count or 0) >= per_day:
        return False

    budget = await daily_send_budget(supabase, cfg, now=now)
    if budget is not None and budget <= 0:
        return False

    rows = (
        supabase.table("matches")
        .select("job_id, score, jobs(title, company)")
        .eq("user_id", user_id)
        .in_("job_id", unique_ids)
        .gte("score", cfg.instant_match_alert_min_score)
        .not_.is_("credited_at", "null")
        .in_("status", ["new", "viewed", "saved"])
        .order("score", desc=True)
        .execute()
    )
    already = await _fetch_sent_job_ids(user_id, supabase)
    pick = next(
        (
            r for r in (rows.data or [])
            if isinstance(r, dict)
            and r.get("job_id")
            and str(r["job_id"]) not in already
            and float(r.get("score") or 0) >= cfg.instant_match_alert_min_score
        ),
        None,
    )
    if not pick:
        return False

    job = pick.get("jobs") if isinstance(pick.get("jobs"), dict) else {}
    job_id = str(pick["job_id"])
    msg = format_instant_alert(
        _display_name(user),
        job.get("title") or "a new role",
        job.get("company") or "a company",
        float(pick["score"]),
        f"{cfg.app_url.rstrip('/')}/jobs/{job_id}",
    )
    await send_whatsapp_message(
        phone,
        msg,
        message_type=MESSAGE_TYPE,
        user_id=user_id,
        priority=40,
        wait=False,
        idempotency_key=f"instant_match:{user_id}:{job_id}",
    )
    await record_digest_notifications(user_id, [job_id], DEDUP_CHANNEL, supabase, now=now)
    return True
