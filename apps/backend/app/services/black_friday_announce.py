"""Black Friday 2026 announcement: audience, eligibility, paced WhatsApp + email.

`plan_announcement` is pure/read-only (dry-run). `send_announcement` writes: it claims a
campaign_sends row per user+channel (UNIQUE -> never messaged twice), then enqueues the
WhatsApp via notification_queue with staggered send_after (>= 25 s apart) or sends the email.
"""
from __future__ import annotations

import logging
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from supabase import Client

from app.services.black_friday_copy import (
    KIND_EXTENSION,
    KIND_TRIAL,
    TIER_LABEL,
    email_content,
    greeting_name,
    mask_name,
    whatsapp_text,
)
from app.services.black_friday_trial import (
    ACTION_EXTEND,
    ACTION_TRIAL,
    CAMPAIGN_KEY,
    TRIAL_END,
    _fetch_all,
    build_plan,
)
from app.services.quiet_hours import user_in_quiet_hours

logger = logging.getLogger(__name__)

MIN_GAP_SECONDS = 25.0
MAX_JITTER_SECONDS = 5.0
SEND_WINDOW_LOCAL = (8, 19)  # Africa/Lusaka hours in which --apply may start
PHONE_RE = re.compile(r"^\+260\d{9}$")
USER_COLUMNS = (
    "id, full_name, email, phone, whatsapp_number, whatsapp_verified, whatsapp_alerts, "
    "alert_frequency, email_notifications_enabled, quiet_hours_start, quiet_hours_end, "
    "display_timezone, subscription_tier"
)


@dataclass
class Recipient:
    user_id: str
    kind: str
    name: str
    plan: str
    until_text: str
    row: dict[str, Any]


@dataclass
class AnnouncePlan:
    whatsapp: list[Recipient] = field(default_factory=list)
    email: list[Recipient] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1


def _until_text(dt: datetime) -> str:
    local = dt.astimezone(ZoneInfo("Africa/Lusaka"))
    return f"{local.day} {local:%B %Y}"


def delivery_phone(row: dict[str, Any]) -> str | None:
    """Verified WhatsApp number in +260XXXXXXXXX form, else None."""
    if not row.get("whatsapp_verified"):
        return None
    phone = str(row.get("whatsapp_number") or row.get("phone") or "").strip()
    return phone if PHONE_RE.match(phone) else None


def wants_whatsapp(row: dict[str, Any]) -> bool:
    if (row.get("alert_frequency") or "daily").strip().lower() == "muted":
        return False
    return row.get("whatsapp_alerts") is not False and delivery_phone(row) is not None


def wants_email(row: dict[str, Any]) -> bool:
    """Email only when notifications are explicitly ON at send time."""
    if (row.get("alert_frequency") or "daily").strip().lower() == "muted":
        return False
    return row.get("email_notifications_enabled") is True and bool((row.get("email") or "").strip())


def _audience(supabase: Client, *, granted_only: bool) -> list[tuple[str, str, str, datetime]]:
    """(user_id, kind, plan_label, ends_at). granted_only=True uses plan_grants (real); else projects."""
    out: list[tuple[str, str, str, datetime]] = []
    grants = {
        str(g["user_id"]): g
        for g in (supabase.table("plan_grants").select("*").eq("campaign_key", CAMPAIGN_KEY).execute().data or [])
    }
    for uid, g in grants.items():
        kind = KIND_TRIAL if g["kind"] == "trial" else KIND_EXTENSION
        ends = datetime.fromisoformat(str(g["new_expires_at"]).replace("Z", "+00:00"))
        out.append((uid, kind, TIER_LABEL.get(g.get("new_tier") or "", "your"), ends))
    if granted_only:
        return out
    for item in build_plan(supabase):  # dry-run projection for users not yet granted
        if item.action == ACTION_TRIAL and item.user_id not in grants:
            out.append((item.user_id, KIND_TRIAL, "Professional", TRIAL_END))
        elif item.action == ACTION_EXTEND and item.user_id not in grants and item.new_expires_at:
            label = TIER_LABEL.get(item.prior.get("tier") or "", "your")
            out.append((item.user_id, KIND_EXTENSION, label, item.new_expires_at))
    return out


def plan_announcement(supabase: Client, *, granted_only: bool = False) -> AnnouncePlan:
    result = AnnouncePlan()
    users = {str(u["id"]): u for u in _fetch_all(supabase, "users", USER_COLUMNS)}
    sent = {
        (str(r["user_id"]), r["channel"])
        for r in (supabase.table("campaign_sends").select("user_id, channel").eq("campaign_key", CAMPAIGN_KEY).execute().data or [])
    }
    for uid, kind, plan, ends in _audience(supabase, granted_only=granted_only):
        row = users.get(uid)
        if row is None:
            result.skip("user_missing")
            continue
        rec = Recipient(uid, kind, greeting_name(row.get("full_name")), plan, _until_text(ends), row)
        if (uid, "whatsapp") in sent:
            result.skip("whatsapp_already_sent")
        elif wants_whatsapp(row):
            result.whatsapp.append(rec)
        else:
            result.skip("whatsapp_not_eligible")
        if (uid, "email") in sent:
            result.skip("email_already_sent")
        elif wants_email(row):
            result.email.append(rec)
        else:
            result.skip("email_not_eligible")
    return result


def schedule_times(count: int, start: datetime, *, rng: random.Random | None = None) -> list[datetime]:
    """`count` send times, each at least MIN_GAP_SECONDS after the previous (plus 0-5 s jitter)."""
    r = rng or random.Random()
    times, current = [], start
    for i in range(count):
        if i:
            current += timedelta(seconds=MIN_GAP_SECONDS + r.uniform(0, MAX_JITTER_SECONDS))
        times.append(current)
    return times


def inside_send_window(now: datetime) -> bool:
    hour = now.astimezone(ZoneInfo("Africa/Lusaka")).hour
    return SEND_WINDOW_LOCAL[0] <= hour < SEND_WINDOW_LOCAL[1]


def _claim(supabase: Client, uid: str, channel: str, when: datetime | None) -> bool:
    try:
        supabase.table("campaign_sends").insert(
            {"campaign_key": CAMPAIGN_KEY, "user_id": uid, "channel": channel,
             "scheduled_for": when.isoformat() if when else None}
        ).execute()
        return True
    except Exception:
        return False  # UNIQUE violation -> already claimed


def _release(supabase: Client, uid: str, channel: str) -> None:
    supabase.table("campaign_sends").delete().eq("campaign_key", CAMPAIGN_KEY).eq("user_id", uid).eq("channel", channel).execute()


async def send_announcement(
    supabase: Client, plan: AnnouncePlan, *, start: datetime, rng: random.Random | None = None
) -> dict[str, int]:
    """Enqueue paced WhatsApps and send emails. Safe to re-run (ledger dedupe)."""
    from app.services.email import send_campaign_email
    from app.services.notification_queue.enqueue import enqueue_notification

    stats = {"whatsapp_queued": 0, "whatsapp_skipped": 0, "email_sent": 0, "email_failed": 0, "email_skipped": 0}
    times = schedule_times(len(plan.whatsapp), start, rng=rng)
    for rec, when in zip(plan.whatsapp, times):
        if user_in_quiet_hours(rec.row, when) or not _claim(supabase, rec.user_id, "whatsapp", when):
            stats["whatsapp_skipped"] += 1
            continue
        try:
            qid = await enqueue_notification(
                supabase,
                phone=delivery_phone(rec.row),
                body=whatsapp_text(rec.name, rec.kind, plan=rec.plan, until_text=rec.until_text),
                message_type="campaign_black_friday",
                user_id=rec.user_id,
                priority=10,
                idempotency_key=f"{CAMPAIGN_KEY}:whatsapp:{rec.user_id}",
                send_after=when,
            )
            supabase.table("campaign_sends").update({"queue_id": qid}).eq("campaign_key", CAMPAIGN_KEY).eq(
                "user_id", rec.user_id).eq("channel", "whatsapp").execute()
            stats["whatsapp_queued"] += 1
        except Exception:
            logger.warning("black friday whatsapp enqueue failed", exc_info=True)
            _release(supabase, rec.user_id, "whatsapp")
            stats["whatsapp_skipped"] += 1
    for rec in plan.email:
        if not _claim(supabase, rec.user_id, "email", None):
            stats["email_skipped"] += 1
            continue
        subject, html = email_content(rec.name, rec.kind, plan=rec.plan, until_text=rec.until_text)
        ok = send_campaign_email(rec.row["email"], subject, html, idempotency_key=f"{CAMPAIGN_KEY}:email:{rec.user_id}")
        if ok:
            stats["email_sent"] += 1
        else:
            _release(supabase, rec.user_id, "email")
            stats["email_failed"] += 1
    return stats
