"""Per-target scrape health bookkeeping (migration 191)."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)

MAX_ERROR_CHARS = 500


class TargetScrapeError(Exception):
    """The target page could not be fetched at all (as opposed to 0 items found)."""


def record_target_result(
    supabase: Client,
    target: dict[str, Any],
    now: datetime,
    error: str | None = None,
) -> None:
    """Stamp last_scraped_at plus ok/error state. Never raises.

    Failures also stamp last_scraped_at so a poison target is retried after its
    normal interval instead of on every hourly tick.
    """
    patch: dict[str, Any] = {"last_scraped_at": now.isoformat()}
    if error is None:
        patch.update(
            last_status="ok",
            last_error=None,
            last_success_at=now.isoformat(),
            consecutive_failures=0,
        )
    else:
        patch.update(
            last_status="error",
            last_error=error[:MAX_ERROR_CHARS],
            last_error_at=now.isoformat(),
            consecutive_failures=int(target.get("consecutive_failures") or 0) + 1,
        )
    try:
        supabase.table("scrape_targets").update(patch).eq("id", target["id"]).execute()
    except Exception as exc:
        logger.warning("scrape target status update failed id=%s: %s", target.get("id"), exc)
        try:
            supabase.table("scrape_targets").update(
                {"last_scraped_at": now.isoformat()}
            ).eq("id", target["id"]).execute()
        except Exception:
            logger.warning("scrape target last_scraped_at fallback failed id=%s", target.get("id"))
