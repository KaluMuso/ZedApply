"""Weekly referral-only WhatsApp broadcast.

Safe-by-default: only users who would also receive the WhatsApp digest
(paid tier, WhatsApp is a preferred channel, verified, not STOPped, not
muted) and who are outside their quiet hours are messaged. Sends are queued
(not sent inline) so the central pacing in the queue dispatcher spaces them
out, and each user gets at most one referral message per ISO week.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.daily_digest import _delivery_phone, _display_name
from app.services.notification_channels import eligible_for_whatsapp_marketing
from app.services.notification_queue.pacing import SendBudget
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

METRIC = "referral_weekly"
MESSAGE_TYPE = "referral_broadcast"

_USER_FIELDS = (
    "id, phone, whatsapp_number, whatsapp_verified, whatsapp_alerts, full_name, "
    "referral_code, subscription_tier, preferred_notification_channel, "
    "alert_frequency, quiet_hours_start, quiet_hours_end, display_timezone"
)


async def run_weekly_referral_broadcast(supabase: Client) -> dict[str, int]:
    """Queue a referral nudge for every eligible active WhatsApp user."""
    settings = get_settings()
    app_url = settings.app_url.rstrip("/")
    now = datetime.now(timezone.utc)
    iso = now.isocalendar()
    week_key = f"{iso[0]}-W{iso[1]:02d}"
    queued = skipped = failed = 0
    skipped_ineligible = 0

    users = (
        supabase.table("users")
        .select(_USER_FIELDS)
        .eq("is_active", True)
        .eq("whatsapp_verified", True)
        .execute()
    )
    budget = await SendBudget.create(supabase, settings)

    for user in users.data or []:
        uid = str(user["id"])
        phone = _delivery_phone(user)
        code = user.get("referral_code") or ""
        if not phone or not code:
            skipped += 1
            continue
        if not eligible_for_whatsapp_marketing(user, now):
            skipped += 1
            skipped_ineligible += 1
            continue
        if not budget.take():
            logger.warning("referral broadcast stopped: daily WhatsApp cap reached")
            break

        signups = (
            supabase.table("referral_events")
            .select("id", count="exact")
            .eq("referrer_user_id", uid)
            .execute()
        )
        paid = (
            supabase.table("referral_events")
            .select("id", count="exact")
            .eq("referrer_user_id", uid)
            .in_("status", ["paid", "rewarded"])
            .execute()
        )
        clicks = (
            supabase.table("referral_clicks")
            .select("id", count="exact")
            .eq("referrer_user_id", uid)
            .execute()
        )
        msg = (
            f"🎁 *Invite friends, earn rewards*\n\n"
            f"Hi {_display_name(user)}, your ZedApply referral link:\n"
            f"{app_url}/auth?ref={code}\n\n"
            f"Clicks: {clicks.count or 0}\n"
            f"Signups: {signups.count or 0}\n"
            f"Paid referrals: {paid.count or 0}\n\n"
            f"Share on WhatsApp and help friends find jobs in Zambia.\n"
            f"Reply STOP to opt out of these messages."
        )
        try:
            # wait=False: enqueue only; the paced queue dispatcher sends it.
            await send_whatsapp_message(
                phone,
                msg,
                message_type=MESSAGE_TYPE,
                user_id=uid,
                priority=10,
                wait=False,
                idempotency_key=f"referral_broadcast:{uid}:{week_key}",
            )
            queued += 1
        except Exception as exc:
            failed += 1
            record_automation_failure(supabase, METRIC, str(exc))

    if queued:
        record_automation_success(supabase, METRIC, count=queued)
    # "sent" kept for the existing response shape; messages are queued and
    # delivered by the paced dispatcher.
    return {
        "sent": queued,
        "queued": queued,
        "skipped": skipped,
        "skipped_ineligible": skipped_ineligible,
        "failed": failed,
    }
