"""Weekly referral-only WhatsApp broadcast."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.daily_digest import _delivery_phone, _display_name
from app.services.notification_channels import wants_whatsapp_digest
from app.services.quiet_hours import user_in_quiet_hours
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

METRIC = "referral_weekly"


def _iso_week_key(now: datetime) -> str:
    return now.strftime("%G-W%V")


async def run_weekly_referral_broadcast(supabase: Client) -> dict[str, int]:
    """Paid WhatsApp-preference users get referral stats + link (respects quiet hours)."""
    settings = get_settings()
    app_url = settings.app_url.rstrip("/")
    now = datetime.now(timezone.utc)
    week_key = _iso_week_key(now)
    sent = skipped = failed = 0

    users = (
        supabase.table("users")
        .select(
            "id, phone, whatsapp_number, whatsapp_verified, full_name, referral_code, "
            "preferred_notification_channel, subscription_tier, "
            "quiet_hours_start, quiet_hours_end, display_timezone"
        )
        .eq("is_active", True)
        .eq("whatsapp_verified", True)
        .execute()
    )

    for user in users.data or []:
        uid = str(user["id"])
        phone = _delivery_phone(user)
        code = user.get("referral_code") or ""
        if not phone or not code:
            skipped += 1
            continue
        if not wants_whatsapp_digest(user):
            skipped += 1
            continue
        if user_in_quiet_hours(user, now):
            skipped += 1
            continue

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
            f"Share on WhatsApp and help friends find jobs in Zambia."
        )
        try:
            result = await send_whatsapp_message(
                phone,
                msg,
                message_type="referral_weekly",
                user_id=uid,
                wait=False,
                idempotency_key=f"referral_weekly/{uid}/{week_key}",
            )
            if result.get("queued"):
                sent += 1
            else:
                sent += 1
        except Exception as exc:
            failed += 1
            record_automation_failure(supabase, METRIC, str(exc))

    if sent:
        record_automation_success(supabase, METRIC, count=sent)
    return {"sent": sent, "skipped": skipped, "failed": failed}
