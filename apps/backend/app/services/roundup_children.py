"""Quality gate for children split out of a "roundup" post (deep_enrich).

A roundup post ("Jobs in Zambia this week") lists many roles. Children that
inherit the parent's apply path and have no live deadline are dead on arrival
(94% of jobwebzambia children never go live), so they are dropped instead of
being inserted into the review queue.

Keep a child only if BOTH hold:
  1. it has its OWN apply path (URL / email / phone that differs from the
     parent's, i.e. not merely inherited), and
  2. its closing date is today or later, or it has no date and the parent post
     is recent (``RECENT_POST_DAYS``).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.services.job_expiry import parse_closing_date
from app.services.job_quality import normalize_contact_phone

logger = logging.getLogger(__name__)

RECENT_POST_DAYS = 7

REASON_KEEP = "keep"
REASON_NO_OWN_APPLY = "no_own_apply_path"
REASON_EXPIRED = "expired"
REASON_NO_DATE_STALE = "no_date_stale_post"


@dataclass
class RoundupChildStats:
    """Counters logged once per split."""

    kept: int = 0
    dropped_no_own_apply: int = 0
    dropped_expired: int = 0
    dropped_no_date_stale: int = 0

    @property
    def dropped(self) -> int:
        return self.dropped_no_own_apply + self.dropped_expired + self.dropped_no_date_stale

    def record(self, reason: str) -> None:
        if reason == REASON_KEEP:
            self.kept += 1
        elif reason == REASON_NO_OWN_APPLY:
            self.dropped_no_own_apply += 1
        elif reason == REASON_EXPIRED:
            self.dropped_expired += 1
        else:
            self.dropped_no_date_stale += 1

    def summary(self) -> str:
        return (
            f"kept={self.kept} dropped={self.dropped} "
            f"(no_own_apply={self.dropped_no_own_apply}, expired={self.dropped_expired}, "
            f"no_date_stale={self.dropped_no_date_stale})"
        )


def _norm(value: Any) -> str:
    return str(value or "").strip().lower().rstrip("/")


def has_own_apply_path(role: Any, parent: dict[str, Any]) -> bool:
    """True when the role carries an apply URL/email/phone not inherited from the parent."""
    parent_urls = {_norm(parent.get("apply_url")), _norm(parent.get("source_url"))} - {""}
    url = _norm(getattr(role, "apply_url", None))
    if url.startswith(("http://", "https://")) and url not in parent_urls:
        return True
    email = _norm(getattr(role, "apply_email", None))
    if "@" in email and email != _norm(parent.get("apply_email")):
        return True
    phone = normalize_contact_phone(getattr(role, "contact_phone", None))
    if phone and phone != normalize_contact_phone(parent.get("contact_phone")):
        return True
    return False


def _parent_is_recent(parent: dict[str, Any], today: date) -> bool:
    posted = parent.get("posted_at") or parent.get("created_at")
    if isinstance(posted, str):
        try:
            posted = datetime.fromisoformat(posted.replace("Z", "+00:00"))
        except ValueError:
            posted = None
    if isinstance(posted, datetime):
        posted_day = posted.astimezone(timezone.utc).date() if posted.tzinfo else posted.date()
    elif isinstance(posted, date):
        posted_day = posted
    else:
        return False
    return posted_day >= today - timedelta(days=RECENT_POST_DAYS)


def evaluate_roundup_child(
    role: Any, parent: dict[str, Any], *, today: date | None = None
) -> tuple[bool, str]:
    """Return ``(keep, reason)`` for one child of a split roundup post."""
    today = today or date.today()
    if not has_own_apply_path(role, parent):
        return False, REASON_NO_OWN_APPLY
    closing = parse_closing_date(getattr(role, "closing_date", None))
    if closing is not None:
        if closing < today:
            return False, REASON_EXPIRED
        return True, REASON_KEEP
    if _parent_is_recent(parent, today):
        return True, REASON_KEEP
    return False, REASON_NO_DATE_STALE
