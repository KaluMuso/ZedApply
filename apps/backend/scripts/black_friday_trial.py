"""Black Friday 2026 plan grants. DRY-RUN by default; pass --apply to write.

  cd apps/backend
  python scripts/black_friday_trial.py            # prints counts only, writes nothing
  python scripts/black_friday_trial.py --apply    # grants trial / +30 days, resets match quota

Idempotent: users already in plan_grants for this campaign are skipped, so a second
run changes nothing. Prints aggregate counts only (no phones, emails or names).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.black_friday_trial import (  # noqa: E402
    ACTION_SKIP,
    CAMPAIGN_KEY,
    apply_item,
    build_plan,
    summarize,
)


def main(argv: list[str] | None = None, supabase=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="actually write (default is dry-run)")
    args = parser.parse_args(argv)

    if supabase is None:
        from app.core.deps import get_supabase

        supabase = get_supabase()

    plan = build_plan(supabase)
    report = {"campaign": CAMPAIGN_KEY, "mode": "APPLY" if args.apply else "DRY-RUN", **summarize(plan)}
    if args.apply:
        applied = failed = 0
        for item in plan:
            if item.action == ACTION_SKIP:
                continue
            try:
                applied += 1 if apply_item(supabase, item) else 0
            except Exception as exc:  # keep going; the ledger makes a re-run safe
                failed += 1
                print(f"FAILED user={item.user_id[:8]}... {type(exc).__name__}", file=sys.stderr)
        report.update({"applied": applied, "failed": failed})
    else:
        report["note"] = "nothing written; re-run with --apply to grant"
    print(json.dumps(report, indent=2))
    return 1 if report.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
