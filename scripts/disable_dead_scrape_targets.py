#!/usr/bin/env python3
"""Disable scrape targets that never produce live jobs. DRY RUN by default.

A target is disabled (is_active=false; the row is kept) when it published 0
jobs/tenders in the last --days (default 60) AND has >= --min-runs (default 3)
consecutive failures or consecutive "ok but nothing found" runs. Targets younger
than --days are never touched. Needs migration 199 applied (consecutive_empty_runs,
jobs.scrape_target_id).

    python scripts/disable_dead_scrape_targets.py              # preview only
    python scripts/disable_dead_scrape_targets.py --apply      # actually disable
    python scripts/disable_dead_scrape_targets.py --days 60 --min-runs 5 --apply

Requires SUPABASE_URL and SUPABASE_SERVICE_KEY (or SUPABASE_KEY) in the environment.
Re-enable any target from Admin > Scrape Targets ("Enable").
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent / "apps" / "backend"
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.services.dead_scrape_targets import (  # noqa: E402
    DEFAULT_DAYS,
    DEFAULT_MIN_RUNS,
    count_published_by_target,
    evaluate_targets,
)


def _client():
    from supabase import create_client

    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY", "")
    if not url or not key:
        sys.exit("Set SUPABASE_URL and SUPABASE_SERVICE_KEY (or SUPABASE_KEY).")
    return create_client(url, key)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="actually disable (default: dry run)")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS)
    ap.add_argument("--min-runs", type=int, default=DEFAULT_MIN_RUNS)
    args = ap.parse_args(argv)

    supabase = _client()
    targets = supabase.table("scrape_targets").select("*").execute().data or []
    since = (datetime.now(timezone.utc) - timedelta(days=args.days)).isoformat()
    published = count_published_by_target(supabase, targets, since_iso=since)
    verdicts = evaluate_targets(targets, published, days=args.days, min_runs=args.min_runs)

    dead = [v for v in verdicts if v.dead]
    print(f"{'ACTION':<9} {'COMPANY':<28} {'PUB':>4} {'FAIL':>5} {'EMPTY':>6}  REASON")
    for v in verdicts:
        action = "DISABLE" if v.dead else "keep"
        print(
            f"{action:<9} {v.company_name[:28]:<28} {v.published:>4} "
            f"{v.consecutive_failures:>5} {v.consecutive_empty_runs:>6}  {v.reason}"
        )
    print(f"\n{len(dead)} of {len(verdicts)} targets are dead.")

    if not dead:
        return 0
    if not args.apply:
        print("Dry run: nothing changed. Re-run with --apply to disable them.")
        return 0
    for v in dead:
        supabase.table("scrape_targets").update({"is_active": False}).eq("id", v.target_id).execute()
    print(f"Disabled {len(dead)} targets (rows kept; re-enable from the admin Scrape Targets tab).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
