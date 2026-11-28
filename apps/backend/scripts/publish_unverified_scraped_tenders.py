#!/usr/bin/env python3
"""Publish tenders that scrape targets saved hidden (is_active=false).

Scraped tenders used to be inserted with is_active=false and no admin way to
publish them. They now go live as authenticity_status='unverified'. This
one-off script does the same for rows already in the table.

The tenders table has no explicit "source" or "deactivation reason" column, so
this uses conservative proxies. A tender is published only if ALL hold:
  * is_active = false and authenticity_status = 'unverified'
  * procuring_entity matches the company_name of a scrape_targets row with
    target_type='tenders' (that is how the scraper stamps its rows)
  * closing_date is null or in the future
  * no admin touched it: authenticity_verified_at / _by_user_id /
    authenticity_notes are all empty, and updated_at is within 60s of
    created_at (admin edits bump updated_at via trigger)

Usage (from apps/backend, or `docker exec zedcv-backend python scripts/...`):
  python scripts/publish_unverified_scraped_tenders.py            # dry run
  python scripts/publish_unverified_scraped_tenders.py --apply    # write
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("JWT_SECRET", "unused-by-backfill-scripts")

_UNTOUCHED_SECONDS = 60
_PAGE = 1000


def _parse(ts: Any) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def is_publishable(row: dict[str, Any], scraped_entities: set[str], now: datetime) -> bool:
    if row.get("is_active") or row.get("authenticity_status") != "unverified":
        return False
    if (row.get("procuring_entity") or "") not in scraped_entities:
        return False
    closing = _parse(row.get("closing_date"))
    if closing is not None and closing <= now:
        return False
    if (
        row.get("authenticity_verified_at")
        or row.get("authenticity_verified_by_user_id")
        or (row.get("authenticity_notes") or "").strip()
    ):
        return False
    created, updated = _parse(row.get("created_at")), _parse(row.get("updated_at"))
    if created and updated and (updated - created).total_seconds() > _UNTOUCHED_SECONDS:
        return False
    return True


def run(supabase: Any, *, apply: bool, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    targets = (
        supabase.table("scrape_targets")
        .select("company_name")
        .eq("target_type", "tenders")
        .execute()
        .data
        or []
    )
    entities = {t["company_name"] for t in targets if t.get("company_name")}
    rows = (
        supabase.table("tenders")
        .select(
            "id, title, procuring_entity, is_active, authenticity_status, closing_date, "
            "authenticity_verified_at, authenticity_verified_by_user_id, "
            "authenticity_notes, created_at, updated_at"
        )
        .eq("is_active", False)
        .eq("authenticity_status", "unverified")
        .limit(_PAGE)
        .execute()
        .data
        or []
    )
    candidates = [r for r in rows if is_publishable(r, entities, now)]
    for r in candidates:
        print(f"{'PUBLISH' if apply else 'would publish'}: {r['id']} | {r.get('procuring_entity')} | {r.get('title')}")
        if apply:
            supabase.table("tenders").update({"is_active": True}).eq("id", r["id"]).execute()
    print(
        f"{'Published' if apply else 'Dry run:'} {len(candidates)} of {len(rows)} hidden unverified tenders"
        + ("" if apply else " (re-run with --apply to write)")
    )
    return {"scanned": len(rows), "eligible": len(candidates), "published": len(candidates) if apply else 0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    args = parser.parse_args()

    from app.core.config import get_settings
    from supabase import create_client

    settings = get_settings()
    run(create_client(settings.supabase_url, settings.supabase_key), apply=args.apply)


if __name__ == "__main__":
    main()
