"""Weekly WhatsApp growth broadcast — matches, tips, referral reminder."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.daily_digest import (
    _delivery_phone,
    _display_name,
    _select_digest_matches,
    format_weekly_digest_message,
    fetch_upcoming_interviews,
)
from app.services.notification_channels import alerts_not_muted, wants_whatsapp_digest
from app.services.notification_queue.pacing import SendBudget
from app.services.quiet_hours import user_in_quiet_hours
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

METRIC = "weekly_growth_loop"


def _referral_stats(supabase: Client, user_id: str) -> dict[str, int]:
    signups = (
        supabase.table("referral_events")
        .select("id", count="exact")
        .eq("referrer_user_id", user_id)
        .execute()
    )
    paid = (
        supabase.table("referral_events")
        .select("id", count="exact")
        .eq("referrer_user_id", user_id)
        .eq("status", "paid")
        .execute()
    )
    return {
        "invites": signups.count or 0,
        "paid": paid.count or 0,
    }


async def run_weekly_whatsapp_growth_loop(supabase: Client) -> dict[str, int]:
    """Sunday/Monday broadcast: matches + career tip + referral CTA."""
    settings = get_settings()
    if not settings.weekly_growth_loop_enabled:
        return {"sent": 0, "skipped": 0, "failed": 0}

    now = datetime.now(timezone.utc)
    sent = skipped = failed = 0
    app_url = settings.app_url.rstrip("/")

    users = (
        supabase.table("users")
        .select(
            "id, phone, full_name, whatsapp_number, whatsapp_verified, whatsapp_alerts, alert_frequency, "
            "preferred_notification_channel, subscription_tier, referral_code, "
            "quiet_hours_start, quiet_hours_end, display_timezone"
        )
        .eq("is_active", True)
        .execute()
    )

    budget = await SendBudget.create(supabase, settings)
    for user in users.data or []:
        uid = user.get("id")
        phone = _delivery_phone(user)
        if (
            not uid
            or not phone
            or not wants_whatsapp_digest(user)
            or not alerts_not_muted(user)
        ):
            skipped += 1
            continue
        if not budget.take():
            logger.warning("weekly growth loop stopped: daily WhatsApp cap reached")
            break
        if user_in_quiet_hours(user, now):
            skipped += 1
            continue

        matches = await _select_digest_matches(
            str(uid),
            supabase,
            min_score=settings.min_match_score,
            top_n=5,
        )
        upcoming = await fetch_upcoming_interviews(str(uid), supabase, now=now)
        base_msg = format_weekly_digest_message(
            _display_name(user),
            matches,
            upcoming_interviews=upcoming,
            referral_code=user.get("referral_code"),
        )
        stats = _referral_stats(supabase, str(uid))
        ref_code = user.get("referral_code") or ""
        extra = (
            f"\n\n💼 *Career tip:* Upload a fresh CV weekly — ZedApply re-matches you automatically."
            f"\n\n🎁 *Invite friends:* {app_url}/auth?ref={ref_code}"
            f"\nYour invites: {stats['invites']} · Paid conversions: {stats['paid']}"
        )
        try:
            await send_whatsapp_message(phone, base_msg + extra)
            sent += 1
        except Exception as exc:
            failed += 1
            record_automation_failure(supabase, METRIC, str(exc))
            logger.warning("weekly growth WA failed user=%s", uid, exc_info=True)

    if sent:
        record_automation_success(supabase, METRIC, count=sent)
    return {"sent": sent, "skipped": skipped, "failed": failed}
