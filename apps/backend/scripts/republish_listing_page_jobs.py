#!/usr/bin/env python3
"""Publish LinkedIn / GoZambiaJobs jobs that now pass review via listing-page apply.

Re-evaluates recent LinkedIn and GoZambiaJobs jobs that have no real apply
path (pending review, auto-dismissed, or inactive 'pending_enrich'), uses the
listing page as the apply path (apply_source='listing_page') and publishes only
those that pass the existing compute_review_state checks (description length,
skills count, not tender, not expired). Live GoZambiaJobs rows whose apply_url
is an ad/promo link (Airtel Money, sister sites) get the listing URL instead.

DRY RUN by default. Needs migration 195 applied before --apply.

    cd apps/backend && python scripts/republish_listing_page_jobs.py
    cd apps/backend && python scripts/republish_listing_page_jobs.py --days 60 --apply

Requires SUPABASE_URL and SUPABASE_KEY (or SUPABASE_SERVICE_KEY).
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

os.environ.setdefault("SUPABASE_KEY", os.environ.get("SUPABASE_SERVICE_KEY", ""))
os.environ.setdefault("JWT_SECRET", "unused-by-backfill-scripts")

from app.services.listing_page_backfill import SELECT_COLUMNS, evaluate_row  # noqa: E402

log = logging.getLogger("republish_listing_page_jobs")

BOARD_FILTERS = ("linkedin.com/jobs/view", "gozambiajobs.com/jobs/")


def fetch_candidates(supabase: Any, *, days: int, limit: int) -> list[dict[str, Any]]:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    seen: dict[str, dict[str, Any]] = {}
    for board in BOARD_FILTERS:
        offset = 0
        while len(seen) < limit:
            page = (
                supabase.table("jobs")
                .select(SELECT_COLUMNS)
                .ilike("source_url", f"%{board}%")
                .gte("created_at", since)
                .not_.is_("embedding", "null")
                .order("created_at", desc=True)
                .range(offset, offset + 499)
                .execute()
                .data
                or []
            )
            for row in page:
                seen[str(row["id"])] = row
            if len(page) < 500:
                break
            offset += 500
    return list(seen.values())[:limit]


def skills_counts(supabase: Any, job_ids: list[str]) -> dict[str, int]:
    counts: Counter = Counter()
    for i in range(0, len(job_ids), 100):
        rows = (
            supabase.table("job_skills")
            .select("job_id")
            .in_("job_id", job_ids[i : i + 100])
            .execute()
            .data
            or []
        )
        counts.update(str(r["job_id"]) for r in rows)
    return dict(counts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    parser.add_argument("--days", type=int, default=60, help="look back this many days")
    parser.add_argument("--limit", type=int, default=3000)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    from app.core.deps import get_supabase

    supabase = get_supabase()
    rows = fetch_candidates(supabase, days=args.days, limit=args.limit)
    counts = skills_counts(supabase, [str(r["id"]) for r in rows])
    summary: Counter = Counter()
    decisions = []
    for row in rows:
        decision = evaluate_row(row, counts.get(str(row["id"]), 0))
        decisions.append((row, decision))
        summary[(decision.action, decision.reason, decision.site or "-")] += 1

    log.info("scanned=%d mode=%s", len(rows), "APPLY" if args.apply else "DRY-RUN")
    for (action, reason, site), n in sorted(summary.items(), key=lambda kv: (-kv[1], kv[0])):
        log.info("%-14s %-34s %-13s %d", action, reason, site, n)

    todo = [(r, d) for r, d in decisions if d.action != "skip"]
    log.info("would change %d row(s): %s", len(todo), dict(Counter(d.action for _, d in todo)))
    if not args.apply:
        log.info("dry run only - re-run with --apply to write")
        return 0

    done = 0
    for row, decision in todo:
        supabase.table("jobs").update(decision.patch).eq("id", row["id"]).execute()
        done += 1
    log.info("updated %d row(s)", done)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
