"""Inactive-user re-engagement for growth automation."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from supabase import Client

from app.core.config import get_settings
from app.services.daily_digest import (
    _delivery_phone,
    _display_name,
    _select_digest_matches,
    format_daily_digest_message,
    record_digest_notifications,
    WHATSAPP_DAILY_DIGEST_CHANNEL,
    EMAIL_DAILY_DIGEST_CHANNEL,
)
from app.services.email import send_daily_digest_email
from app.services.notification_channels import wants_email_digest, wants_whatsapp_digest
from app.services.notification_queue.pacing import SendBudget
from app.services.quiet_hours import user_in_quiet_hours
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

RetentionTier = Literal["3d", "7d", "14d", "30d"]

_RETENTION_DAYS: dict[RetentionTier, int] = {
    "3d": 3,
    "7d": 7,
    "14d": 14,
    "30d": 30,
}

_USER_SELECT = (
    "id, phone, email, full_name, whatsapp_number, whatsapp_verified, whatsapp_alerts, "
    "alert_frequency, email_notifications_enabled, preferred_notification_channel, "
    "subscription_tier, quiet_hours_start, quiet_hours_end, display_timezone, "
    "referral_code, last_notification_at, last_auto_match_at, updated_at, created_at"
)

_RETENTION_MESSAGES: dict[RetentionTier, str] = {
    "3d": "We noticed you haven't checked ZedApply recently. Here are fresh matches for you:",
    "7d": "It's been a week — new jobs have been posted that match your profile:",
    "14d": "Don't miss out! These roles were posted while you were away:",
    "30d": "We've missed you! Here's what's new in the Zambian job market:",
}


def _last_activity(row: dict[str, Any]) -> datetime | None:
    """Best-effort last-activity timestamp from available columns."""
    candidates: list[datetime] = []
    for key in ("last_notification_at", "last_auto_match_at", "updated_at", "created_at"):
        raw = row.get(key)
        if not raw:
            continue
        try:
            parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            candidates.append(parsed)
        except (TypeError, ValueError):
            continue
    return max(candidates) if candidates else None


async def _eligible_inactive_users(
    supabase: Client,
    *,
    tier: RetentionTier,
    now: datetime,
) -> list[dict[str, Any]]:
    """Users inactive for exactly tier window (within 1-day band)."""
    days = _RETENTION_DAYS[tier]
    inactive_since = now - timedelta(days=days)
    inactive_before = now - timedelta(days=days - 1)

    result = (
        supabase.table("users")
        .select(_USER_SELECT)
        .neq("alert_frequency", "muted")
        .execute()
    )
    eligible: list[dict[str, Any]] = []
    for row in result.data or []:
        if not isinstance(row, dict):
            continue
        last = _last_activity(row)
        if last is None:
            continue
        if inactive_since <= last < inactive_before:
            eligible.append(row)
    return eligible


async def run_retention_campaign(
    supabase: Client,
    *,
    tier: RetentionTier,
) -> dict[str, int]:
    """Send re-engagement messages to users inactive for the given tier."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    users = await _eligible_inactive_users(supabase, tier=tier, now=now)

    sent_email = sent_whatsapp = skipped = failed = 0
    intro = _RETENTION_MESSAGES[tier]

    for user in users:
        user_id = user.get("id")
        if not user_id:
            continue

        matches = await _select_digest_matches(
            str(user_id),
            supabase,
            min_score=settings.min_match_score,
        )
        if not matches:
            skipped += 1
            continue

        name = _display_name(user)

        if wants_email_digest(user) and user.get("email"):
            ok = await send_daily_digest_email(
                str(user_id),
                user.get("email") or "",
                name,
                matches,
                supabase,
                digest_date=now.date().isoformat(),
            )
            if ok:
                await record_digest_notifications(
                    str(user_id),
                    [str(m["job_id"]) for m in matches if m.get("job_id")],
                    EMAIL_DAILY_DIGEST_CHANNEL,
                    supabase,
                    now=now,
                )
                sent_email += 1
            else:
                failed += 1

        phone = _delivery_phone(user)
        if phone and wants_whatsapp_digest(user) and not user_in_quiet_hours(user, now):
            message = f"{intro}\n\n{format_daily_digest_message(name, matches)}"
            try:
                await send_whatsapp_message(phone, message)
                await record_digest_notifications(
                    str(user_id),
                    [str(m["job_id"]) for m in matches if m.get("job_id")],
                    WHATSAPP_DAILY_DIGEST_CHANNEL,
                    supabase,
                    now=now,
                )
                sent_whatsapp += 1
            except Exception:
                logger.warning(
                    "retention WhatsApp failed user=%s tier=%s",
                    user_id,
                    tier,
                    exc_info=True,
                )
                failed += 1

    return {
        "tier": tier,
        "eligible": len(users),
        "sent_email": sent_email,
        "sent_whatsapp": sent_whatsapp,
        "skipped": skipped,
        "failed": failed,
    }


async def run_referral_weekly_digest(supabase: Client) -> dict[str, int]:
    """Weekly referral nudge: invite friends and earn rewards."""
    now = datetime.now(timezone.utc)
    sent = skipped = failed = 0

    result = (
        supabase.table("users")
        .select(
            "id, phone, email, full_name, whatsapp_number, whatsapp_verified, whatsapp_alerts, "
            "referral_code, preferred_notification_channel, subscription_tier, "
            "whatsapp_verified, email_notifications_enabled"
        )
        .not_.is_("referral_code", "null")
        .neq("alert_frequency", "muted")
        .execute()
    )

    budget = await SendBudget.create(supabase)
    for user in result.data or []:
        if not isinstance(user, dict):
            continue
        user_id = user.get("id")
        code = user.get("referral_code")
        if not user_id or not code:
            continue

        # Fetch referral stats
        signups = (
            supabase.table("referral_events")
            .select("id", count="exact")
            .eq("referrer_user_id", user_id)
            .execute()
        )
        signup_count = signups.count or len(signups.data or [])
        qualified = (
            supabase.table("referral_events")
            .select("id", count="exact")
            .eq("referrer_user_id", user_id)
            .in_("status", ["qualified", "paid", "rewarded"])
            .execute()
        )
        qualified_count = qualified.count or len(qualified.data or [])

        link = f"https://zedapply.com/auth?ref={code}"
        message = (
            f"Hi {_display_name(user)}! Invite friends and earn rewards on ZedApply.\n\n"
            f"Your referral link: {link}\n"
            f"Friends invited: {signup_count}\n"
            f"Qualified referrals: {qualified_count}\n\n"
            f"Earn +5 bonus matches for every friend who subscribes. "
            f"Share on WhatsApp or Facebook today!"
        )

        phone = _delivery_phone(user)
        if (
            phone
            and wants_whatsapp_digest(user)
            and not user_in_quiet_hours(user, now)
            and budget.take()
        ):
            try:
                await send_whatsapp_message(phone, message)
                sent += 1
            except Exception:
                failed += 1
        else:
            skipped += 1

    return {"sent": sent, "skipped": skipped, "failed": failed}
