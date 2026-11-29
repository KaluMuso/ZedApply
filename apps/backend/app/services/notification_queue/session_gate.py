"""Pre-send WAHA session gate + throttled "session down" admin alert.

A WAHA session that is not WORKING (logged out, SCAN_QR_CODE, STOPPED) makes
every sendText fail with 422. Without a gate each queued item burns a retry
attempt and each request blocks on delivery. The gate checks the session once
(cached briefly), and callers keep items retryable instead of failing them.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

OK_TTL_SECONDS = 30.0
DOWN_TTL_SECONDS = 60.0
# Seconds before an item blocked by a dead session is retried.
UNAVAILABLE_RETRY_SECONDS = 300
SESSION_FLAP_GUARD_MINUTES = 60
SESSION_ALERT_CACHE_KEY = "admin_alerts:waha_session_down"

# {"ok": bool, "reason": str, "until": monotonic deadline}
_cache: dict[str, Any] = {}


def invalidate_session_cache() -> None:
    _cache.clear()


def session_unavailable_reason(session_name: str, status: str | None) -> str:
    if status in (None, "unreachable"):
        return f"WAHA is unreachable (session '{session_name}')"
    return (
        f"WAHA session '{session_name}' is not WORKING (status={status}). "
        "Re-link WhatsApp: see docs/WAHA_RECONNECT.md"
    )


async def fetch_session_status(settings: Settings) -> dict[str, Any]:
    """Fresh (uncached) status of the configured WAHA session."""
    name = settings.waha_session_name or "default"
    out: dict[str, Any] = {
        "session_name": name,
        "reachable": False,
        "status": "unreachable",
        "working": False,
        "engine": None,
    }
    if not settings.waha_api_url:
        out["status"] = "not_configured"
        return out
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(
                f"{settings.waha_api_url.rstrip('/')}/api/sessions",
                headers={"X-Api-Key": settings.waha_api_key},
                params={"all": "true"},
            )
    except Exception as exc:
        out["error"] = str(exc)[:300]
        return out
    out["reachable"] = True
    if r.status_code != 200:
        out["status"] = f"http_{r.status_code}"
        return out
    sessions = r.json() if r.content else []
    match = next(
        (s for s in sessions if isinstance(s, dict) and s.get("name") == name), None
    ) if isinstance(sessions, list) else None
    if match is None:
        out["status"] = "no_session"
        return out
    out["status"] = str(match.get("status") or "unknown")
    out["working"] = out["status"] == "WORKING"
    out["engine"] = (match.get("engine") or {}).get("engine") if isinstance(
        match.get("engine"), dict
    ) else None
    return out


async def check_session_ready(settings: Settings | None = None) -> tuple[bool, str]:
    """Return (ok, reason). Cached ~30s when OK, ~60s when down.

    When not WORKING, try the idempotent session start once per cache window
    (the boot hook's recovery) before declaring the session down.
    """
    cfg = settings or get_settings()
    now = time.monotonic()
    if _cache and now < _cache.get("until", 0):
        return _cache["ok"], _cache["reason"]

    from app.services.whatsapp import ensure_session_started

    name = cfg.waha_session_name or "default"
    ok = False
    try:
        ok = await ensure_session_started(name, timeout_seconds=15)
    except Exception:
        logger.exception("session gate: ensure_session_started failed")
    if ok:
        reason, ttl = "", OK_TTL_SECONDS
    else:
        status = (await fetch_session_status(cfg)).get("status")
        reason, ttl = session_unavailable_reason(name, status), DOWN_TTL_SECONDS
    _cache.update({"ok": ok, "reason": reason, "until": time.monotonic() + ttl})
    return ok, reason


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def claim_incident_alert(supabase, settings: Settings, reason: str) -> bool:
    """True when THIS call should notify the admin about the outage.

    One alert per incident: once ``incident_open`` is stored, further
    "down" signals are silent until :func:`close_incident` (recovery) - or,
    when ``admin_alert_repeat_hours`` > 0, until that many hours passed. A new
    incident within SESSION_FLAP_GUARD_MINUTES of the previous alert is also
    suppressed so a flapping session cannot page repeatedly.
    """
    from app.services.admin_alerts import load_alert_state, save_alert_state

    state = load_alert_state(supabase, SESSION_ALERT_CACHE_KEY)
    last = _parse_ts(state.get("last_alert_at"))
    now = datetime.now(timezone.utc)
    if state.get("incident_open"):
        repeat = int(getattr(settings, "admin_alert_repeat_hours", 0) or 0)
        if not repeat or (last and now - last < timedelta(hours=repeat)):
            return False
    elif last and now - last < timedelta(minutes=SESSION_FLAP_GUARD_MINUTES):
        return False
    save_alert_state(
        supabase,
        SESSION_ALERT_CACHE_KEY,
        {"last_alert_at": now.isoformat(), "reason": reason, "incident_open": True},
    )
    return True


def close_incident(supabase) -> bool:
    """Mark the outage recovered. True when an incident was actually open
    (caller sends the single recovery message)."""
    from app.services.admin_alerts import load_alert_state, save_alert_state

    state = load_alert_state(supabase, SESSION_ALERT_CACHE_KEY)
    if not state.get("incident_open"):
        return False
    save_alert_state(
        supabase,
        SESSION_ALERT_CACHE_KEY,
        {
            **state,
            "incident_open": False,
            "recovered_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return True


def send_session_down_email(settings: Settings, reason: str) -> bool:
    if not settings.resend_api_key or not settings.contact_email:
        return False
    from app.services.email import send_admin_email

    return bool(
        send_admin_email(
            settings.contact_email,
            "ZedApply WAHA Alert",
            f"<p>{reason}</p><p>WhatsApp messages are paused (kept in the queue, "
            "nothing is lost) until the session is WORKING again. "
            "Follow docs/WAHA_RECONNECT.md to re-link. You will get ONE message "
            "when it recovers.</p>",
        )
    )


def send_session_recovered_email(settings: Settings) -> bool:
    if not settings.resend_api_key or not settings.contact_email:
        return False
    from app.services.email import send_admin_email

    return bool(
        send_admin_email(
            settings.contact_email,
            "ZedApply WAHA recovered",
            "<p>The WhatsApp session is WORKING again. Queued messages are "
            "being delivered (paced).</p>",
        )
    )


async def alert_session_down_once(
    supabase, settings: Settings, reason: str
) -> bool:
    """Send ONE admin email per incident. Returns True if this call alerted."""
    if not claim_incident_alert(supabase, settings, reason):
        return False
    send_session_down_email(settings, reason)
    return True
