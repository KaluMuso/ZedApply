"""Background force-scrape of a single scrape_target with run-status tracking.

The endpoint used to run the whole scrape (Playwright fallback can take ~50s
per target) synchronously inside the request, so the admin saw gateway
timeouts with no trace of what happened. Runs now execute as a BackgroundTask
and write progress to scrape_target_runs (mirrors the tender pipeline's
tender_ingestion_runs flow).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from fastapi.concurrency import run_in_threadpool
from supabase import Client

from app.services.scrape_target_status import record_target_result

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _update_run(supabase: Client, run_id: str, patch: dict[str, Any]) -> None:
    try:
        supabase.table("scrape_target_runs").update(patch).eq("id", run_id).execute()
    except Exception as exc:
        logger.warning("scrape run-status update failed run=%s: %s", run_id, exc)


def _insert_tender(
    supabase: Client,
    *,
    company_name: str,
    title: str,
    apply_url: str,
    item: dict[str, Any],
    now: datetime,
) -> bool:
    dup_url = (
        supabase.table("tenders").select("id").eq("source_url", apply_url).execute()
    )
    if dup_url.data:
        return False
    dup_title = (
        supabase.table("tenders")
        .select("id")
        .eq("title", title)
        .eq("procuring_entity", company_name)
        .execute()
    )
    if dup_title.data:
        return False

    closing_date_str = item.get("closing_date", "")
    try:
        dt = datetime.fromisoformat(closing_date_str.replace("Z", "+00:00"))
        cd_iso = dt.isoformat()
    except Exception as exc:
        logger.warning(
            "tender closing_date parse failed (%r), defaulting to +14 days: %s",
            closing_date_str,
            exc,
        )
        cd_iso = (now + timedelta(days=14)).isoformat()

    supabase.table("tenders").insert(
        {
            "title": title,
            "procuring_entity": company_name,
            "category": item.get("category", ""),
            "province": item.get("province", "National"),
            "closing_date": cd_iso,
            "source_url": apply_url,
            "authenticity_status": "unverified",
            "is_active": False,
        }
    ).execute()
    return True


def _insert_job(
    supabase: Client,
    *,
    company_name: str,
    title: str,
    apply_url: str,
    item: dict[str, Any],
) -> bool:
    dup_url = supabase.table("jobs").select("id").eq("source_url", apply_url).execute()
    if dup_url.data:
        return False
    dup_title = (
        supabase.table("jobs")
        .select("id")
        .eq("title", title)
        .eq("company", company_name)
        .execute()
    )
    if dup_title.data:
        return False

    supabase.table("jobs").insert(
        {
            "title": title,
            "company": company_name,
            "location": item.get("location", "").strip(),
            "description": (item.get("description") or "").strip() or None,
            "source_url": apply_url,
            "is_review_required": True,
            "is_active": False,
        }
    ).execute()
    return True


async def run_force_scrape(
    supabase: Client,
    run_id: str,
    target: dict[str, Any],
) -> None:
    """Scrape one target, inserting new rows; record outcome on the run row."""
    from app.services.target_scraper import (
        fetch_and_extract_jobs,
        fetch_and_extract_tenders,
    )

    target_id = str(target["id"])
    company_name = target["company_name"]
    url = target["url"]
    target_type = target.get("target_type", "jobs")
    now = datetime.now(timezone.utc)

    # Claim the target up front so the hourly n8n trigger's interval check
    # skips it mid-run (also means a timed-out run still shows an attempt).
    def _claim() -> None:
        supabase.table("scrape_targets").update(
            {"last_scraped_at": now.isoformat()}
        ).eq("id", target_id).execute()

    try:
        await run_in_threadpool(_claim)

        if target_type == "tenders":
            items = await fetch_and_extract_tenders(company_name, url)
        else:
            items = await fetch_and_extract_jobs(company_name, url)

        await run_in_threadpool(
            _update_run,
            supabase,
            run_id,
            {"items_found": len(items), "heartbeat_at": _now_iso()},
        )

        new_inserted = 0
        for item in items:
            title = item.get("title", "").strip()
            apply_url = item.get("apply_url", "").strip()
            if not title or not apply_url:
                continue
            if apply_url.startswith("/"):
                parsed_base = urlparse(url)
                apply_url = f"{parsed_base.scheme}://{parsed_base.netloc}{apply_url}"

            def _insert_one(item=item, title=title, apply_url=apply_url) -> bool:
                if target_type == "tenders":
                    return _insert_tender(
                        supabase,
                        company_name=company_name,
                        title=title,
                        apply_url=apply_url,
                        item=item,
                        now=now,
                    )
                return _insert_job(
                    supabase,
                    company_name=company_name,
                    title=title,
                    apply_url=apply_url,
                    item=item,
                )

            try:
                if await run_in_threadpool(_insert_one):
                    new_inserted += 1
            except Exception as exc:
                logger.warning(
                    "force scrape insert failed target=%s title=%r: %s",
                    target_id,
                    title,
                    exc,
                )

        await run_in_threadpool(record_target_result, supabase, target, now)
        await run_in_threadpool(
            _update_run,
            supabase,
            run_id,
            {
                "status": "complete",
                "items_found": len(items),
                "new_inserted": new_inserted,
                "finished_at": _now_iso(),
            },
        )
    except Exception as exc:
        logger.error("force scrape failed target=%s: %s", target_id, exc, exc_info=True)
        await run_in_threadpool(record_target_result, supabase, target, now, str(exc))
        await run_in_threadpool(
            _update_run,
            supabase,
            run_id,
            {
                "status": "failed",
                "error": str(exc)[:500],
                "finished_at": _now_iso(),
            },
        )


def cleanup_zombie_scrape_runs(supabase: Client, *, stale_minutes: int = 15) -> None:
    """Mark stale 'running' force-scrape runs failed (e.g. container restart)."""
    cutoff = (
        datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)
    ).isoformat()
    supabase.table("scrape_target_runs").update(
        {
            "status": "failed",
            "error": "zombie run (no heartbeat after restart)",
            "finished_at": _now_iso(),
        }
    ).eq("status", "running").lt("started_at", cutoff).execute()
