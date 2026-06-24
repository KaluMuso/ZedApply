"""Weekly referral-only WhatsApp broadcast."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.daily_digest import _delivery_phone, _display_name
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

METRIC = "referral_weekly"


async def run_weekly_referral_broadcast(supabase: Client) -> dict[str, int]:
    """Every active user with WhatsApp gets referral stats + link."""
    settings = get_settings()
    app_url = settings.app_url.rstrip("/")
    sent = skipped = failed = 0

    users = (
        supabase.table("users")
        .select(
            "id, phone, whatsapp_number, whatsapp_verified, full_name, referral_code"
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
            await send_whatsapp_message(phone, msg)
            sent += 1
        except Exception as exc:
            failed += 1
            record_automation_failure(supabase, METRIC, str(exc))

    if sent:
        record_automation_success(supabase, METRIC, count=sent)
    return {"sent": sent, "skipped": skipped, "failed": failed}
