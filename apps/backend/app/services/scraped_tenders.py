"""Row builder for tenders discovered by scrape targets.

Shared by target_scraper (scheduled) and force_scrape (admin-triggered) so both
paths publish identically: live immediately, authenticity 'unverified'.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def build_scraped_tender_row(
    *,
    company_name: str,
    title: str,
    apply_url: str,
    item: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Return the tenders insert payload, or None if the item must be skipped.

    Guards: empty title, and closing dates already in the past. An unparseable
    closing date falls back to now + 14 days (existing behaviour).
    """
    title = (title or "").strip()
    if not title:
        return None
    now = now or datetime.now(timezone.utc)

    closing_date_str = item.get("closing_date") or ""
    try:
        dt = datetime.fromisoformat(str(closing_date_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt < now:
            logger.info("skip scraped tender %r: closing_date %s already passed", title, dt)
            return None
        cd_iso = dt.isoformat()
    except Exception as exc:
        logger.warning(
            "tender closing_date parse failed (%r), defaulting to +14 days: %s",
            closing_date_str,
            exc,
        )
        cd_iso = (now + timedelta(days=14)).isoformat()

    return {
        "title": title,
        "procuring_entity": company_name,
        "category": item.get("category", ""),
        "province": item.get("province", "National"),
        "closing_date": cd_iso,
        "source_url": apply_url,
        "authenticity_status": "unverified",
        "is_active": bool(get_settings().scraped_tenders_auto_publish),
    }
