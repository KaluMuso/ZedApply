"""Daily match digest batching — email (Resend) and WhatsApp (Starter+)."""
from __future__ import annotations

import hashlib
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from supabase import Client

from app.core.config import get_settings
from app.services.email import send_daily_digest_email
from app.services.matching import run_matching_for_user
from app.services.names import usable_first_name
from app.services.notification_channels import (
    alerts_not_muted,
    wants_email_digest,
    wants_whatsapp_digest,
)
from app.services.notification_delivery import record_notification_failure
from app.services.notification_queue.pacing import SendBudget
from app.services.quiet_hours import user_in_quiet_hours
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

EMAIL_DAILY_DIGEST_CHANNEL = "email_digest"
WHATSAPP_DAILY_DIGEST_CHANNEL = "whatsapp_daily_digest"
EMAIL_WEEKLY_DIGEST_CHANNEL = "email_weekly_digest"
WHATSAPP_WEEKLY_DIGEST_CHANNEL = "whatsapp_weekly_digest"
DIGEST_MATCH_LIMIT = 100
DIGEST_TOP_N = 3
WEEKLY_DIGEST_TOP_N = 5
JOB_RECENCY_HOURS = 24
UPCOMING_INTERVIEW_HOURS = 48
STOP_FOOTER = "\nReply STOP to opt out of these messages."

_USER_SELECT = (
    "id, phone, email, full_name, whatsapp_number, whatsapp_verified, whatsapp_alerts, "
    "alert_frequency, email_notifications_enabled, preferred_notification_channel, "
    "subscription_tier, quiet_hours_start, quiet_hours_end, display_timezone, "
    "referral_code"
)


def _display_name(row: dict[str, Any]) -> str:
    """Greeting name; neutral "there" for missing/placeholder names."""
    return usable_first_name(row.get("full_name")) or "there"


def _delivery_phone(row: dict[str, Any]) -> str | None:
    if row.get("whatsapp_verified") and row.get("whatsapp_number"):
        return str(row["whatsapp_number"])
    phone = row.get("phone")
    return str(phone) if phone else None


def _digest_slot_reached(
    user_id: str,
    now: datetime,
    *,
    start_hour: int,
    end_hour: int,
    tz_offset: int,
) -> bool:
    """True once this user's deterministic jittered slot in the local send
    window [start, end) has arrived.

    A 07:00 cron would otherwise fire every user's digest in the same burst and
    trip WAHA's rate limit. Each user is assigned a stable per-day slot inside
    the window (hash of user_id + date, so re-runs pick the SAME minute and the
    dedup stays idempotent). The digest cron should tick every ~15 min across
    the window; a user sends on the first tick after their slot. ``start >= end``
    disables the spread (always ready). Before the window opens no one is ready;
    after it closes everyone is (catch-up).
    """
    if start_hour >= end_hour:
        return True
    local = now + timedelta(hours=tz_offset)
    window_minutes = (end_hour - start_hour) * 60
    seed = f"{user_id}:{local.date().isoformat()}"
    jitter = int(hashlib.sha256(seed.encode()).hexdigest(), 16) % window_minutes
    slot = local.replace(
        hour=start_hour, minute=0, second=0, microsecond=0
    ) + timedelta(minutes=jitter)
    return local >= slot


def format_daily_digest_message(
    name: str,
    matches: list[dict[str, Any]],
    *,
    upcoming_interviews: list[dict[str, Any]] | None = None,
    referral_code: str | None = None,
    weekly: bool = False,
) -> str:
    """WhatsApp-friendly digest text."""
    greeting = f"Weekly roundup for {name}!" if weekly else f"Good morning {name}!"
    lines: list[str] = [greeting]
    interviews = upcoming_interviews or []

    if interviews:
        lines.append("\nUpcoming interviews (next 48h):")
        for item in interviews:
            title = item.get("job_title") or "Role"
            company = item.get("job_company") or "Company"
            when = item.get("interview_date") or "soon"
            lines.append(f"• {title} at {company} — {when}")

    if matches:
        lines.append(f"\nHere are your {len(matches)} new matches for today:\n")
        for index, match in enumerate(matches, start=1):
            title = match.get("job_title") or "Role"
            company = match.get("job_company") or "Company"
            score = round(float(match.get("final_score") or match.get("score") or 0))
            lines.append(f"{index}. {title} at {company} ({score}% match)")
        lines.append(
            "\nReply 1, 2, or 3 to apply, or open ZedApply for details."
        )
    elif interviews:
        lines.append("\nOpen ZedApply to review your application board.")

    if referral_code:
        settings = get_settings()
        base = settings.app_url.rstrip("/")
        invite = f"{base}/auth?ref={referral_code}&utm_source=digest&utm_medium=whatsapp"
        lines.append(
            f"\nForward this job to a friend to get more matches! Your link: {invite}"
        )

    lines.append(STOP_FOOTER)
    return "\n".join(lines)


async def fetch_upcoming_interviews(
    user_id: str,
    supabase: Client,
    *,
    now: datetime,
) -> list[dict[str, Any]]:
    """Saved jobs with interview_date within the next 48 hours."""
    horizon = now + timedelta(hours=UPCOMING_INTERVIEW_HOURS)
    today = now.date()
    end_date = horizon.date()
    result = (
        supabase.table("saved_jobs")
        .select(
            "job_id, interview_date, application_notes, application_status, "
            "jobs(title, company)"
        )
        .eq("user_id", user_id)
        .not_.is_("interview_date", "null")
        .gte("interview_date", today.isoformat())
        .lte("interview_date", end_date.isoformat())
        .order("interview_date")
        .execute()
    )
    upcoming: list[dict[str, Any]] = []
    for row in result.data or []:
        if not isinstance(row, dict):
            continue
        nested = row.get("jobs") if isinstance(row.get("jobs"), dict) else {}
        interview_raw = row.get("interview_date")
        interview_date: date | None = None
        if isinstance(interview_raw, str):
            try:
                interview_date = date.fromisoformat(interview_raw[:10])
            except ValueError:
                interview_date = None
        elif isinstance(interview_raw, date):
            interview_date = interview_raw
        upcoming.append(
            {
                "job_id": str(row.get("job_id") or ""),
                "job_title": nested.get("title") or "Role",
                "job_company": nested.get("company") or "Company",
                "interview_date": interview_date.isoformat() if interview_date else None,
                "application_notes": row.get("application_notes"),
                "application_status": row.get("application_status"),
            }
        )
    return upcoming


async def _sent_digest_today(
    user_id: str, supabase: Client, channel: str, now: datetime
) -> bool:
    """True when a digest on ``channel`` was already recorded for this user
    today. Guards the fuzzed multi-tick cron: without it, a later tick would
    skip the already-sent 3 jobs and send the NEXT 3 — a user with many matches
    would get several digests a day instead of one."""
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        res = (
            supabase.table("user_notifications")
            .select("job_id")
            .eq("user_id", user_id)
            .eq("channel", channel)
            .gte("sent_at", start.isoformat())
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        return False


async def _fetch_sent_job_ids(user_id: str, supabase: Client) -> set[str]:
    result = (
        supabase.table("user_notifications")
        .select("job_id")
        .eq("user_id", user_id)
        .execute()
    )
    return {
        str(row["job_id"])
        for row in (result.data or [])
        if isinstance(row, dict) and row.get("job_id")
    }


async def _select_digest_matches(
    user_id: str,
    supabase: Client,
    *,
    min_score: float,
    top_n: int = DIGEST_TOP_N,
) -> list[dict[str, Any]]:
    """Top N RPC matches not yet sent on ANY channel."""
    try:
        rpc_rows = await run_matching_for_user(
            user_id,
            supabase,
            limit=DIGEST_MATCH_LIMIT,
            min_score=min_score,
        )
    except ValueError:
        return []
    except Exception:
        logger.warning("daily digest RPC failed for user=%s", user_id, exc_info=True)
        return []

    if not rpc_rows:
        return []

    sent_ids = await _fetch_sent_job_ids(user_id, supabase)

    selected: list[dict[str, Any]] = []
    seen: set[str] = set()  # guarantee the N jobs in ONE digest are distinct
    for row in rpc_rows:
        if not isinstance(row, dict):
            continue
        job_id = row.get("job_id")
        if not job_id:
            continue
        jid = str(job_id)
        # Skip jobs already sent on any channel (cross-digest) and any duplicate
        # RPC row for the same job (within-digest) — never repeat a job.
        if jid in sent_ids or jid in seen:
            continue
        seen.add(jid)
        selected.append(row)
        if len(selected) >= top_n:
            break
    return _attach_job_labels(selected, supabase)


def _attach_job_labels(
    selected: list[dict[str, Any]], supabase: Client
) -> list[dict[str, Any]]:
    """Fill job_title/job_company on RPC match rows.

    The matching RPC returns job_id + scores only, but the digest formatters
    read job_title/job_company — without this join every digest line rendered
    the fallbacks as the literal text "Role at Company (NN% match)".
    Best-effort: on lookup failure the fallbacks still apply.
    """
    ids = [str(r["job_id"]) for r in selected if r.get("job_id")]
    if not ids:
        return selected
    try:
        res = (
            supabase.table("jobs").select("id, title, company").in_("id", ids).execute()
        )
        labels = {str(j["id"]): j for j in (res.data or []) if isinstance(j, dict)}
    except Exception:
        logger.warning("digest job label lookup failed", exc_info=True)
        return selected
    for row in selected:
        job = labels.get(str(row.get("job_id")))
        if job:
            row.setdefault("job_title", job.get("title"))
            row.setdefault("job_company", job.get("company"))
    return selected


async def record_digest_notifications(
    user_id: str,
    job_ids: list[str],
    channel: str,
    supabase: Client,
    *,
    now: datetime | None = None,
) -> None:
    unique_ids = list(dict.fromkeys(jid for jid in job_ids if jid))
    if not unique_ids:
        return
    sent_at = (now or datetime.now(timezone.utc)).isoformat()
    rows = [
        {
            "user_id": user_id,
            "job_id": job_id,
            "channel": channel,
            "sent_at": sent_at,
        }
        for job_id in unique_ids
    ]
    supabase.table("user_notifications").upsert(
        rows,
        on_conflict="user_id,job_id,channel",
    ).execute()


def format_weekly_digest_message(
    name: str,
    matches: list[dict[str, Any]],
    *,
    upcoming_interviews: list[dict[str, Any]] | None = None,
    referral_code: str | None = None,
) -> str:
    """WhatsApp-friendly weekly roundup."""
    lines: list[str] = [f"Your weekly job roundup, {name}!"]
    interviews = upcoming_interviews or []

    if interviews:
        lines.append("\nUpcoming interviews (next 48h):")
        for item in interviews:
            title = item.get("job_title") or "Role"
            company = item.get("job_company") or "Company"
            when = item.get("interview_date") or "soon"
            lines.append(f"• {title} at {company} — {when}")

    if matches:
        lines.append(f"\nTop {len(matches)} matches this week:\n")
        for index, match in enumerate(matches, start=1):
            title = match.get("job_title") or "Role"
            company = match.get("job_company") or "Company"
            score = round(float(match.get("final_score") or match.get("score") or 0))
            lines.append(f"{index}. {title} at {company} ({score}% match)")
        lines.append(
            "\nReply 1, 2, or 3 to apply, or open ZedApply for details."
        )
    elif interviews:
        lines.append("\nOpen ZedApply to review your application board.")

    settings = get_settings()
    app_url = settings.app_url.rstrip("/")
    lines.append(f"\n{app_url}/matches")
    if referral_code:
        lines.append(f"Invite friends: {app_url}/auth?ref={referral_code}")
    lines.append(STOP_FOOTER)
    return "\n".join(lines)


async def _eligible_users(
    supabase: Client,
    *,
    alert_frequency: str,
) -> list[dict[str, Any]]:
    users_res = (
        supabase.table("users")
        .select(_USER_SELECT)
        .eq("alert_frequency", alert_frequency)
        .execute()
    )
    return [row for row in (users_res.data or []) if isinstance(row, dict)]


async def _eligible_daily_users(supabase: Client) -> list[dict[str, Any]]:
    return await _eligible_users(supabase, alert_frequency="daily")


async def _eligible_weekly_users(supabase: Client) -> list[dict[str, Any]]:
    """Weekly digest runs on Mondays only (CAT)."""
    now_cat = datetime.now(ZoneInfo("Africa/Lusaka"))
    if now_cat.weekday() != 0:
        return []
    return await _eligible_users(supabase, alert_frequency="weekly")


async def _run_email_digest_for_users(
    users: list[dict[str, Any]],
    supabase: Client,
) -> dict[str, int]:
    """Send email digests for a pre-filtered user list."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    sent = skipped = failed = 0

    for user in users:
        user_id = user.get("id")
        if not user_id or not wants_email_digest(user):
            continue
        if not alerts_not_muted(user):
            continue
        # One email digest per user per day, however often the endpoint is hit.
        if await _sent_digest_today(
            str(user_id), supabase, EMAIL_DAILY_DIGEST_CHANNEL, now
        ):
            skipped += 1
            continue

        matches = await _select_digest_matches(
            str(user_id),
            supabase,
            min_score=settings.min_match_score,
        )
        upcoming = await fetch_upcoming_interviews(str(user_id), supabase, now=now)
        if not matches and not upcoming:
            skipped += 1
            continue

        ok = await send_daily_digest_email(
            str(user_id),
            user.get("email") or "",
            _display_name(user),
            matches,
            supabase,
            digest_date=now.date().isoformat(),
            upcoming_interviews=upcoming,
        )
        if ok:
            if matches:
                await record_digest_notifications(
                    str(user_id),
                    [str(m["job_id"]) for m in matches if m.get("job_id")],
                    EMAIL_DAILY_DIGEST_CHANNEL,
                    supabase,
                    now=now,
                )
            sent += 1
        else:
            record_notification_failure(
                supabase,
                channel=EMAIL_DAILY_DIGEST_CHANNEL,
                user_id=str(user_id),
                destination=str(user.get("email") or ""),
                error_message="resend daily digest failed after retries",
            )
            failed += 1

    return {"sent": sent, "skipped": skipped, "failed": failed}


async def run_email_daily_digest(supabase: Client) -> dict[str, int]:
    """Send daily digests via Resend for users on the email channel."""
    return await _run_email_digest_for_users(
        await _eligible_daily_users(supabase),
        supabase,
    )


async def run_email_weekly_digest(supabase: Client) -> dict[str, int]:
    """Send weekly digests via Resend for users with alert_frequency=weekly (Mondays)."""
    return await _run_email_digest_for_users(
        await _eligible_weekly_users(supabase),
        supabase,
    )


async def _run_whatsapp_digest_for_users(
    users: list[dict[str, Any]],
    supabase: Client,
    *,
    slot_window: tuple[int, int, int] | None = None,
) -> dict[str, int]:
    """Send WhatsApp digests for a pre-filtered user list.

    ``slot_window`` = (start_hour, end_hour, tz_offset). When set, a user is
    only sent once their deterministic jittered slot in that window has arrived,
    spreading the batch so it doesn't burst. None sends immediately.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    sent = skipped = failed = quiet_hours_skipped = window_skipped = 0
    budget = await SendBudget.create(supabase, settings)

    for user in users:
        user_id = user.get("id")
        phone = _delivery_phone(user) if user_id else None
        if not user_id or not phone or not wants_whatsapp_digest(user):
            continue
        if budget.exhausted:
            logger.warning("WhatsApp digest stopped: daily send cap reached")
            break

        if user_in_quiet_hours(user, now):
            quiet_hours_skipped += 1
            continue

        if slot_window is not None and not _digest_slot_reached(
            str(user_id), now,
            start_hour=slot_window[0], end_hour=slot_window[1], tz_offset=slot_window[2],
        ):
            window_skipped += 1
            continue

        # One digest per user per day — a later cron tick must not send the
        # NEXT 3 matches on top of the ones already delivered this morning.
        if await _sent_digest_today(
            str(user_id), supabase, WHATSAPP_DAILY_DIGEST_CHANNEL, now
        ):
            skipped += 1
            continue

        matches = await _select_digest_matches(
            str(user_id),
            supabase,
            min_score=settings.min_match_score,
        )
        upcoming = await fetch_upcoming_interviews(str(user_id), supabase, now=now)
        if not matches and not upcoming:
            skipped += 1
            continue

        message = format_daily_digest_message(
            _display_name(user),
            matches,
            upcoming_interviews=upcoming,
            referral_code=user.get("referral_code"),
        )
        budget.take()
        try:
            await send_whatsapp_message(phone, message)
        except Exception as exc:
            logger.warning("WhatsApp daily digest failed for user=%s", user_id, exc_info=True)
            record_notification_failure(
                supabase,
                channel=WHATSAPP_DAILY_DIGEST_CHANNEL,
                user_id=str(user_id),
                destination=phone,
                error_message=str(exc),
                payload_preview=message[:200],
            )
            failed += 1
            continue

        # Record match AND interview job_ids so the once-per-day guard also
        # covers interview-only digests (else they'd re-send every tick).
        digest_job_ids = [str(m["job_id"]) for m in matches if m.get("job_id")]
        digest_job_ids += [str(i["job_id"]) for i in upcoming if i.get("job_id")]
        if digest_job_ids:
            await record_digest_notifications(
                str(user_id),
                digest_job_ids,
                WHATSAPP_DAILY_DIGEST_CHANNEL,
                supabase,
                now=now,
            )
        sent += 1

    return {
        "sent": sent,
        "skipped": skipped,
        "failed": failed,
        "quiet_hours_skipped": quiet_hours_skipped,
        "window_skipped": window_skipped,
    }


async def run_whatsapp_daily_digest(supabase: Client) -> dict[str, int]:
    """Send daily digests via WAHA for Starter+ users on the WhatsApp channel.

    Sends are spread across the [start, end) local window (default 07:00-09:00
    CAT) so a single cron fire doesn't burst every user's digest at once — the
    cron should tick every ~15 min across that window.
    """
    s = get_settings()
    return await _run_whatsapp_digest_for_users(
        await _eligible_daily_users(supabase),
        supabase,
        slot_window=(
            s.whatsapp_digest_window_start_hour,
            s.whatsapp_digest_window_end_hour,
            s.channel_post_tz_offset_hours,
        ),
    )


async def run_whatsapp_weekly_digest(supabase: Client) -> dict[str, int]:
    """Send weekly WhatsApp digests for Starter+ users (Mondays only)."""
    return await _run_whatsapp_digest_for_users(
        await _eligible_weekly_users(supabase),
        supabase,
    )


async def build_daily_digest_batch(supabase: Client) -> list[dict[str, str]]:
    """Legacy n8n shape: WhatsApp payloads without sending (prefer run_whatsapp_daily_digest)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payloads: list[dict[str, str]] = []

    for user in await _eligible_daily_users(supabase):
        if not wants_whatsapp_digest(user):
            continue
        user_id = user.get("id")
        phone = _delivery_phone(user)
        if not user_id or not phone:
            continue

        if user_in_quiet_hours(user, now):
            continue

        matches = await _select_digest_matches(
            str(user_id),
            supabase,
            min_score=settings.min_match_score,
        )
        upcoming = await fetch_upcoming_interviews(str(user_id), supabase, now=now)
        if not matches and not upcoming:
            continue

        payloads.append(
            {
                "user_id": str(user_id),
                "phone": phone,
                "message": format_daily_digest_message(
                    _display_name(user),
                    matches,
                    upcoming_interviews=upcoming,
                ),
            }
        )
        if matches:
            await record_digest_notifications(
                str(user_id),
                [str(m["job_id"]) for m in matches if m.get("job_id")],
                WHATSAPP_DAILY_DIGEST_CHANNEL,
                supabase,
                now=now,
            )

    return payloads
