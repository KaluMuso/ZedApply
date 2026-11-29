"""Signed unsubscribe tokens + preference updates for email / WhatsApp.

Tokens are HMAC-signed ``user_id:category`` pairs (no expiry - an unsubscribe
link in an old email must keep working). Categories:

* ``email``    -> users.email_notifications_enabled
* ``whatsapp`` -> users.whatsapp_alerts

Every change is also appended to ``consent_log`` (marketing_email /
marketing_whatsapp) so an explicit opt-out is auditable and a later data
repair can tell it apart from an accidental ``false``.
Transactional messages (OTP, payment receipts) never consult these flags.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
from html import escape
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

CATEGORIES = {
    "email": ("email_notifications_enabled", "marketing_email"),
    "whatsapp": ("whatsapp_alerts", "marketing_whatsapp"),
}


def _key() -> bytes:
    s = get_settings()
    return (s.unsubscribe_secret or s.jwt_secret).encode("utf-8")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: bytes) -> str:
    return _b64(hmac.new(_key(), b"unsubscribe-v1|" + payload, hashlib.sha256).digest())


def make_token(user_id: str, category: str = "email") -> str:
    if category not in CATEGORIES:
        raise ValueError(f"unknown unsubscribe category {category!r}")
    payload = f"{user_id}:{category}".encode()
    return f"{_b64(payload)}.{_sign(payload)}"


def parse_token(token: str) -> tuple[str, str] | None:
    """Return (user_id, category) for a valid token, else None."""
    try:
        body, sig = (token or "").split(".", 1)
        payload = _unb64(body)
        if not hmac.compare_digest(sig, _sign(payload)):
            return None
        user_id, category = payload.decode().rsplit(":", 1)
    except Exception:
        return None
    if category not in CATEGORIES or not user_id:
        return None
    return user_id, category


def unsubscribe_url(user_id: str, category: str = "email") -> str:
    base = get_settings().public_api_url.rstrip("/")
    return f"{base}/api/v1/unsubscribe?token={make_token(user_id, category)}"


def email_footer_html(user_id: str) -> str:
    url = escape(unsubscribe_url(user_id, "email"), quote=True)
    return (
        '<hr style="border:none;border-top:1px solid #ddd;margin:24px 0 12px">'
        '<p style="font-size:12px;color:#666;">You are receiving this because you '
        "have a ZedApply account. "
        f'<a href="{url}">Unsubscribe from these emails</a>.</p>'
    )


def email_headers(user_id: str) -> dict[str, str]:
    """RFC 2369 / 8058 one-click unsubscribe headers."""
    return {
        "List-Unsubscribe": f"<{unsubscribe_url(user_id, 'email')}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def set_preference(supabase: Any, user_id: str, category: str, *, enabled: bool) -> bool:
    """Persist the opt-in/out. Returns False when the user does not exist."""
    column, consent_type = CATEGORIES[category]
    found = supabase.table("users").select("id").eq("id", user_id).limit(1).execute()
    if not found.data:
        return False
    supabase.table("users").update({column: enabled}).eq("id", user_id).execute()
    log_consent(supabase, user_id, consent_type, enabled)
    return True


def log_consent(supabase: Any, user_id: str, consent_type: str, granted: bool) -> None:
    try:
        supabase.table("consent_log").insert(
            {"user_id": user_id, "consent_type": consent_type, "granted": granted}
        ).execute()
    except Exception:
        logger.warning("consent_log write failed user=%s", user_id, exc_info=True)


def page(title: str, body_html: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{escape(title)}</title></head>"
        "<body style='font-family:system-ui,sans-serif;max-width:480px;margin:48px auto;"
        f"padding:0 16px'><h2>{escape(title)}</h2>{body_html}</body></html>"
    )


STOP_KEYWORDS = frozenset({"stop", "unsubscribe", "stop all", "stopall"})
START_KEYWORDS = frozenset({"start", "resume"})


def _find_user_id(supabase: Any, phone: str) -> str | None:
    for column in ("whatsapp_number", "phone"):
        res = supabase.table("users").select("id").eq(column, phone).limit(1).execute()
        if res.data:
            return str(res.data[0]["id"])
    return None


async def handle_whatsapp_keyword(supabase: Any, phone: str, text: str) -> str | None:
    """Handle an inbound STOP / UNSUBSCRIBE / START keyword.

    Mutes (or resumes) WhatsApp digests, alerts and broadcasts for the sender
    via users.whatsapp_alerts and confirms with a one-line reply. Returns
    "stop" / "start" when handled, None when the text is not a keyword (or the
    sender is not a user). OTPs and receipts are unaffected.
    """
    word = " ".join((text or "").strip().lower().split())
    if word in STOP_KEYWORDS:
        enabled, reply, result = (
            False,
            "You're unsubscribed from ZedApply WhatsApp alerts. Reply START to resume.",
            "stop",
        )
    elif word in START_KEYWORDS:
        enabled, reply, result = (
            True,
            "WhatsApp alerts are back on. Reply STOP anytime to opt out.",
            "start",
        )
    else:
        return None
    user_id = _find_user_id(supabase, phone)
    if not user_id:
        return None
    set_preference(supabase, user_id, "whatsapp", enabled=enabled)
    from app.services.whatsapp import send_whatsapp_message

    try:
        await send_whatsapp_message(
            phone, reply, message_type="unsubscribe_ack", user_id=user_id
        )
    except Exception:
        logger.warning("opt-out confirmation reply failed user=%s", user_id, exc_info=True)
    return result
