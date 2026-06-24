"""F6: immediate WhatsApp 'your matches are in' congratulations.

This is a one-time *transactional* message sent right after a user's first
batch of matches is computed (CV uploaded on the web, or sent in via the
WhatsApp/email intake flow). It is intentionally NOT the recurring daily
digest — that stays paid-tier-gated in notification_channels. This welcome
reveal is sent to any tier (including free) as long as the user proved
control of their WhatsApp number (whatsapp_verified), because it's a direct
response to an action they just took.

Idempotency is enforced via the analytics_events table (no new column /
migration needed): we record a `match_congrats_sent` event and skip if one
already exists for the user.
"""
from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings
from app.services.whatsapp import send_match_congrats

logger = logging.getLogger(__name__)

CONGRATS_EVENT = "match_congrats_sent"
CONGRATS_TOP_N = 2


def _record_congrats_event(user_id: str, supabase, properties: dict[str, Any]) -> None:
    """Fire-and-forget write to analytics_events (the idempotency ledger).

    The table is backend-only (migration 024). Never raises — a failure here
    must not block the message the user is about to receive.
    """
    try:
        supabase.table("analytics_events").insert(
            {"event": CONGRATS_EVENT, "properties": properties, "user_id": user_id}
        ).execute()
    except Exception:  # pragma: no cover - logging path
        logger.debug("congrats event write failed for %s", user_id, exc_info=True)


def _user_phone(user_row: dict[str, Any]) -> str:
    return (user_row.get("whatsapp_number") or user_row.get("phone") or "").strip()


def is_eligible_for_congrats(user_row: dict[str, Any]) -> bool:
    """Eligible when the user has a verified WhatsApp number on file."""
    if not user_row.get("whatsapp_verified"):
        return False
    return bool(_user_phone(user_row))


def congrats_matches_from_rows(rows: list[dict]) -> list[dict]:
    """Map fetch_delivered_match_rows rows (matches + nested jobs) to the
    compact shape send_match_congrats expects."""
    out: list[dict] = []
    for row in rows:
        job = row.get("jobs") if isinstance(row, dict) else None
        job = job if isinstance(job, dict) else {}
        out.append(
            {
                "title": job.get("title"),
                "company": job.get("company"),
                "location": job.get("location"),
                "score": row.get("score"),
                "matched_skills": list(row.get("matched_skills") or []),
            }
        )
    return out


def congrats_already_sent(user_id: str, supabase) -> bool:
    """True if we've already sent the welcome congrats to this user.

    Fails open (returns False) on a read error so a transient DB hiccup
    doesn't permanently suppress the message; worst case is a rare repeat.
    """
    try:
        res = (
            supabase.table("analytics_events")
            .select("id")
            .eq("event", CONGRATS_EVENT)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        logger.debug("congrats idempotency check failed for %s", user_id, exc_info=True)
        return False


async def send_first_match_congrats(
    user_id: str,
    matches: list[dict],
    supabase,
    *,
    user_row: dict[str, Any] | None = None,
    force: bool = False,
) -> bool:
    """Send the one-time congratulations WhatsApp. Best-effort; never raises.

    `matches` must be in the compact congrats shape (see
    congrats_matches_from_rows). Returns True only if a message was sent.
    `force` skips the verified-WhatsApp gate — used by the intake flow where
    the user themselves messaged us the CV (consent is implicit) and we reply
    to that exact number.
    """
    if not matches:
        return False
    try:
        if user_row is None:
            res = (
                supabase.table("users")
                .select("full_name, phone, whatsapp_number, whatsapp_verified")
                .eq("id", user_id)
                .single()
                .execute()
            )
            user_row = res.data if isinstance(res.data, dict) else {}

        phone = _user_phone(user_row)
        if not phone:
            return False
        if not force and not is_eligible_for_congrats(user_row):
            return False
        if congrats_already_sent(user_id, supabase):
            return False

        settings = get_settings()
        top = matches[:CONGRATS_TOP_N]
        await send_match_congrats(phone, user_row.get("full_name"), top, settings.app_url)
        _record_congrats_event(
            user_id, supabase, {"count": len(top), "channel": "whatsapp"}
        )
        return True
    except Exception:
        logger.warning(
            "send_first_match_congrats failed for user=%s", user_id, exc_info=True
        )
        return False
