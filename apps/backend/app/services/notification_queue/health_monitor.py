"""WAHA health monitoring — 5-minute checks with admin alerts."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from supabase import Client

from app.core.config import Settings, get_settings
from app.services.notification_queue.enqueue import admin_chat_id_from_settings, enqueue_notification
from app.services.notification_queue.processor import dispatch_queue_item

logger = logging.getLogger(__name__)

ALERT_COOLDOWN_HOURS = 1
RECOVERY_COOLDOWN_MINUTES = 15

# Process-local restart throttle (single prod instance, 300s check loop).
_last_recovery_attempt_at: datetime | None = None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _recovery_allowed(now: datetime) -> bool:
    if _last_recovery_attempt_at is None:
        return True
    return now - _last_recovery_attempt_at >= timedelta(
        minutes=RECOVERY_COOLDOWN_MINUTES
    )


async def _attempt_session_recovery(session_name: str, now: datetime) -> bool:
    """Try to restart a reachable-but-stopped WAHA session.

    WAHA persists creds but never auto-starts sessions, so STARTING/STOPPED/
    FAILED states are usually fixable with the same start call the boot hook
    uses. Returns True when the session reached WORKING.
    """
    global _last_recovery_attempt_at
    _last_recovery_attempt_at = now
    from app.services.whatsapp import ensure_session_started

    try:
        return await ensure_session_started(session_name, timeout_seconds=45)
    except Exception:
        logger.exception("waha auto-recovery attempt failed")
        return False


async def _fetch_sessions(settings: Settings) -> tuple[bool, str | None, list[dict]]:
    """Return (reachable, session_status, sessions_list).

    Retries once before reporting "unreachable" — a single 8s timeout blip
    would otherwise flip the snapshot and page the admin (most observed
    outages recover within one 5-minute check interval).
    """
    if not settings.waha_api_url:
        return False, None, []
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(
                    f"{settings.waha_api_url.rstrip('/')}/api/sessions",
                    headers={"X-Api-Key": settings.waha_api_key},
                )
                if r.status_code != 200:
                    return True, "http_error", []
                sessions = r.json()
                if not isinstance(sessions, list) or not sessions:
                    return True, "no_sessions", []
                working = [s for s in sessions if s.get("status") == "WORKING"]
                if working:
                    return True, "WORKING", sessions
                statuses = {s.get("status") for s in sessions}
                return True, ",".join(sorted(str(x) for x in statuses if x)), sessions
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(2)
    logger.warning("waha health fetch failed after retry: %s", last_exc)
    return False, "unreachable", []


async def _send_admin_email_alert(
    settings: Settings, message: str, *, supabase: Client | None = None
) -> None:
    if not settings.resend_api_key or not settings.contact_email:
        return
    from app.services.email import _send
    from app.services.resend_alerts import queue_resend_ops_whatsapp_alert, report_resend_failure

    html = f"<p>{message}</p><p>Check the admin WhatsApp dashboard.</p>"
    ok = _send(settings.contact_email, "ZedApply WAHA Alert", html)
    if ok:
        return
    report_resend_failure(
        "WAHA health alert email not sent (Resend failure)",
        context={"channel": "waha_health_email"},
    )
    if supabase is not None:
        try:
            await queue_resend_ops_whatsapp_alert(
                supabase,
                settings,
                summary="WAHA alert email failed — check RESEND_API_KEY rotation",
            )
        except Exception:
            logger.exception("resend ops whatsapp alert failed")


async def _send_admin_whatsapp_alert(supabase: Client, settings: Settings, message: str) -> None:
    queue_id = await enqueue_notification(
        supabase,
        body=message,
        message_type="waha_health_alert",
        admin_chat_id=admin_chat_id_from_settings(settings),
        priority=100,
        idempotency_key=f"waha_alert:{_utcnow().strftime('%Y%m%d%H')}",
    )
    await dispatch_queue_item(supabase, queue_id)


async def _send_admin_push_alert(supabase: Client, settings: Settings, message: str) -> None:
    from app.services.web_push import send_payload_to_user, vapid_configured

    if not vapid_configured(settings):
        return
    admin = (
        supabase.table("users")
        .select("id")
        .eq("role", "admin")
        .limit(1)
        .execute()
    )
    if not admin.data:
        return
    await send_payload_to_user(
        admin.data[0]["id"],
        {
            "title": "WAHA session unhealthy",
            "body": message[:180],
            "url": "/admin/whatsapp",
            "tag": "waha-health",
        },
        supabase,
        settings=settings,
    )


async def run_waha_health_check(
    supabase: Client,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Check WAHA session health, persist snapshot, alert on disconnect."""
    cfg = settings or get_settings()
    session_name = cfg.waha_session_name or "default"
    reachable, session_status, sessions = await _fetch_sessions(cfg)
    is_healthy = reachable and session_status == "WORKING"
    now = _utcnow()

    # WAHA reachable but session not WORKING (STARTING/STOPPED/FAILED/...):
    # try the same session start the boot hook uses before paging the admin.
    # 'unreachable' means the container/VM is down — nothing we can restart
    # from here, so that still alerts immediately.
    recovery = None
    if reachable and not is_healthy and _recovery_allowed(now):
        recovered = await _attempt_session_recovery(session_name, now)
        recovery = "auto_restarted" if recovered else "auto_restart_failed"
        if recovered:
            reachable, session_status, sessions = await _fetch_sessions(cfg)
            is_healthy = reachable and session_status == "WORKING"

    snapshot = {
        "session_name": session_name,
        "is_healthy": is_healthy,
        "session_status": session_status,
        "sessions_json": (
            {"sessions": sessions, "recovery": recovery} if recovery else sessions
        ),
        "checked_at": now.isoformat(),
        "dashboard_flag": not is_healthy,
    }

    last = (
        supabase.table("waha_health_snapshots")
        .select("is_healthy, alert_sent_at")
        .order("checked_at", desc=True)
        .limit(1)
        .execute()
    )
    prior_healthy = True
    last_alert_at: str | None = None
    if last.data:
        prior_healthy = bool(last.data[0].get("is_healthy"))
        last_alert_at = last.data[0].get("alert_sent_at")

    alert_sent = False
    if not is_healthy and (prior_healthy or _should_alert(last_alert_at, now)):
        msg = (
            f"WAHA session '{session_name}' is unhealthy "
            f"(status={session_status or 'unknown'}). OTP and WhatsApp digests may fail."
        )
        if recovery == "auto_restart_failed":
            msg += " Automatic session restart was attempted and failed."
        try:
            await _send_admin_email_alert(cfg, msg, supabase=supabase)
        except Exception:
            logger.exception("waha health email alert failed")
        try:
            await _send_admin_whatsapp_alert(supabase, cfg, msg)
        except Exception:
            logger.exception("waha health whatsapp alert failed")
        try:
            await _send_admin_push_alert(supabase, cfg, msg)
        except Exception:
            logger.exception("waha health push alert failed")
        snapshot["alert_sent_at"] = now.isoformat()
        alert_sent = True
    elif last_alert_at:
        snapshot["alert_sent_at"] = last_alert_at

    supabase.table("waha_health_snapshots").insert(snapshot).execute()

    return {
        "is_healthy": is_healthy,
        "session_status": session_status,
        "reachable": reachable,
        "alert_sent": alert_sent,
        "recovery": recovery,
        "checked_at": now.isoformat(),
    }


def _should_alert(last_alert_at: str | None, now: datetime) -> bool:
    if not last_alert_at:
        return True
    try:
        prior = datetime.fromisoformat(last_alert_at.replace("Z", "+00:00"))
        if prior.tzinfo is None:
            prior = prior.replace(tzinfo=timezone.utc)
        return now - prior >= timedelta(hours=ALERT_COOLDOWN_HOURS)
    except ValueError:
        return True


async def get_latest_waha_health(supabase: Client) -> dict[str, Any] | None:
    row = (
        supabase.table("waha_health_snapshots")
        .select("*")
        .order("checked_at", desc=True)
        .limit(1)
        .execute()
    )
    return row.data[0] if row.data else None
