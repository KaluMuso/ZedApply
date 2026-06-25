"""Retention + reactivation — inactive user nudges via WhatsApp + email."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.daily_digest import _delivery_phone, _display_name
from app.services.email import _send
from app.services.notification_channels import wants_email_digest, wants_whatsapp_digest
from app.services.quiet_hours import user_in_quiet_hours
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

METRIC = "retention_engine"

INACTIVITY_THRESHOLDS = (3, 7, 14, 30)


def _inactive_cutoff(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _message_for_days(days: int, name: str, app_url: str, ref: str) -> str:
    if days <= 3:
        return (
            f"Hi {name}, you have new job matches waiting on ZedApply.\n"
            f"👉 {app_url}/matches"
        )
    if days <= 7:
        return (
            f"Hi {name}, trending jobs were posted in Zambia this week.\n"
            f"👉 {app_url}/jobs"
        )
    if days <= 14:
        return (
            f"Hi {name}, complete your profile for better matches.\n"
            f"👉 {app_url}/profile"
        )
    return (
        f"Hi {name}, we miss you! Invite friends and earn rewards.\n"
        f"👉 {app_url}/auth?ref={ref}"
    )


async def run_retention_nudges(supabase: Client) -> dict[str, int]:
    """Nudge users inactive for 3/7/14/30 days (once per threshold window)."""
    settings = get_settings()
    if not settings.retention_engine_enabled:
        return {"sent": 0, "skipped": 0, "failed": 0}

    sent = skipped = failed = 0
    app_url = settings.app_url.rstrip("/")
    today = datetime.now(timezone.utc).date().isoformat()
    now = datetime.now(timezone.utc)

    for days in INACTIVITY_THRESHOLDS:
        cutoff = _inactive_cutoff(days)
        users = (
            supabase.table("users")
            .select(
                "id, email, full_name, phone, whatsapp_number, whatsapp_verified, "
                "preferred_notification_channel, subscription_tier, referral_code, "
                "last_active_at, email_notifications_enabled, "
                "quiet_hours_start, quiet_hours_end, display_timezone"
            )
            .eq("is_active", True)
            .lt("last_active_at", cutoff)
            .not_.is_("last_active_at", "null")
            .limit(200)
            .execute()
        )
        for user in users.data or []:
            uid = str(user["id"])
            kind = f"retention_{days}d"
            existing = (
                supabase.table("channel_publish_log")
                .select("id")
                .is_("job_id", "null")
                .eq("channel", "whatsapp_channel")
                .eq("publish_kind", "retention")
                .like("payload_preview", f"%{kind}%")
                .gte("published_at", cutoff)
                .limit(1)
                .execute()
            )
            if existing.data:
                skipped += 1
                continue

            name = _display_name(user)
            ref = user.get("referral_code") or ""
            text = _message_for_days(days, name, app_url, ref)
            tag = f"{kind}|{today}"

            try:
                delivered = False
                via_whatsapp = False
                phone = _delivery_phone(user)
                if phone and wants_whatsapp_digest(user):
                    if user_in_quiet_hours(user, now):
                        skipped += 1
                        continue
                    via_whatsapp = True
                    result = await send_whatsapp_message(
                        phone,
                        text,
                        message_type=kind,
                        user_id=uid,
                        wait=False,
                        idempotency_key=f"retention/{uid}/{days}/{today}",
                        metadata={
                            "post_send": {
                                "type": "channel_publish_log",
                                "payload": {
                                    "channel": "whatsapp_channel",
                                    "publish_kind": "retention",
                                    "success": True,
                                    "payload_preview": tag,
                                },
                            }
                        },
                    )
                    delivered = bool(result.get("queued") or result.get("status") == "sent")
                elif wants_email_digest(user):
                    email = (user.get("email") or "").strip()
                    if email:
                        delivered = _send(
                            email,
                            "ZedApply — jobs waiting for you",
                            f"<p>{text.replace(chr(10), '<br>')}</p>",
                            idempotency_key=f"retention/{uid}/{days}/{today}",
                        )
                if delivered:
                    sent += 1
                    if not via_whatsapp:
                        supabase.table("channel_publish_log").insert(
                            {
                                "channel": "whatsapp_channel",
                                "publish_kind": "retention",
                                "success": True,
                                "payload_preview": tag,
                            }
                        ).execute()
                else:
                    skipped += 1
            except Exception as exc:
                failed += 1
                record_automation_failure(supabase, METRIC, str(exc))

    if sent:
        record_automation_success(supabase, METRIC, count=sent)
    return {"sent": sent, "skipped": skipped, "failed": failed}
