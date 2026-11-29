"""Single source of truth for "is this listing already closed?" at intake.

Used by every ingest path (n8n/bulk ingest, WhatsApp, deep-link enrichment,
target scraper) so already-expired listings never reach the review queue.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

EXPIRED_AT_INTAKE_REASON = "expired_at_intake"
EXPIRED_REVIEW_REASON = "auto_dismissed_expired"


def parse_closing_date(value: Any) -> date | None:
    """Best-effort ISO date parse; ``None`` when absent/unparseable."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def is_closing_date_past(value: Any, *, today: date | None = None) -> bool:
    """True when ``value`` is a real date strictly before today.

    A listing closing *today* is still open. Missing/invalid dates are never
    treated as expired (they are handled by the no_deadline rules instead).
    """
    parsed = parse_closing_date(value)
    if parsed is None:
        return False
    return parsed < (today or date.today())


def build_expired_dismiss_patch(*, now: datetime | None = None) -> dict[str, Any]:
    """Patch for a row discovered to be expired: hidden and out of the queue."""
    iso = (now or datetime.now(timezone.utc)).isoformat()
    return {
        "is_active": False,
        "is_review_required": False,
        "review_reason": EXPIRED_REVIEW_REASON,
        "admin_review_reason": None,
        "deactivation_reason": EXPIRED_AT_INTAKE_REASON,
        "admin_reviewed_at": iso,
        "updated_at": iso,
    }
