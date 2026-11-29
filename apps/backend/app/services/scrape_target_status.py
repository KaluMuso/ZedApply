"""Per-target scrape health bookkeeping (migration 191)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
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
    items_found: int | None = None,
    new_inserted: int | None = None,
) -> None:
    """Stamp last_scraped_at plus ok/error state. Never raises.

    ``items_found`` / ``new_inserted`` (successful runs) feed the per-target
    yield stats and ``consecutive_empty_runs`` (an "ok" run that found nothing
    is not the same as a healthy target).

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
        if items_found is not None:
            patch["last_items_found"] = items_found
            patch["last_new_inserted"] = new_inserted or 0
            patch["consecutive_empty_runs"] = (
                0
                if items_found > 0
                else int(target.get("consecutive_empty_runs") or 0) + 1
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


YIELD_WINDOW_DAYS = 30


def _published(row: dict[str, Any]) -> bool:
    return row.get("is_active") is True and row.get("is_review_required") is not True


def compute_target_yield(
    supabase: Client,
    targets: list[dict[str, Any]],
    *,
    days: int = YIELD_WINDOW_DAYS,
    now: datetime | None = None,
) -> dict[str, dict[str, int]]:
    """Per-target ``{found, published}`` for rows created in the last ``days``.

    Jobs targets: jobs linked by ``scrape_target_id``. Tenders targets: tenders
    whose ``procuring_entity`` equals the target's company name. Never raises;
    a failed lookup yields zeros so the admin list still loads.
    """
    since = ((now or datetime.now(timezone.utc)) - timedelta(days=days)).isoformat()
    out = {str(t["id"]): {"found": 0, "published": 0} for t in targets}
    job_ids = [str(t["id"]) for t in targets if (t.get("target_type") or "jobs") != "tenders"]
    try:
        if job_ids:
            rows = (
                supabase.table("jobs")
                .select("scrape_target_id, is_active, is_review_required")
                .in_("scrape_target_id", job_ids)
                .gte("created_at", since)
                .limit(5000)
                .execute()
                .data
                or []
            )
            for r in rows:
                bucket = out.get(str(r.get("scrape_target_id")))
                if bucket is not None:
                    bucket["found"] += 1
                    bucket["published"] += 1 if _published(r) else 0
        for t in targets:
            if (t.get("target_type") or "jobs") != "tenders":
                continue
            rows = (
                supabase.table("tenders")
                .select("is_active")
                .eq("procuring_entity", t["company_name"])
                .gte("created_at", since)
                .limit(1000)
                .execute()
                .data
                or []
            )
            bucket = out[str(t["id"])]
            bucket["found"] = len(rows)
            bucket["published"] = sum(1 for r in rows if r.get("is_active") is True)
    except Exception as exc:
        logger.warning("scrape target yield lookup failed: %s", exc)
    return out
