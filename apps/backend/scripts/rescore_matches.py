#!/usr/bin/env python3
"""Re-score stored matches with the current match_jobs_for_user RPC.

Updates score components in place (preserves status, credited_at and quota).
Existing 'new'/'viewed' matches that the RPC no longer returns (e.g. non-job
listings, below the semantic gate) are set to score 0 so they drop out of the
feed. Saved/applied matches are re-scored but never zeroed.

    cd apps/backend && python scripts/rescore_matches.py --all            # dry run
    cd apps/backend && python scripts/rescore_matches.py --all --apply
    cd apps/backend && python scripts/rescore_matches.py --user-id <uuid> --apply

Requires SUPABASE_URL and SUPABASE_KEY (or SUPABASE_SERVICE_KEY).
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

os.environ.setdefault("SUPABASE_KEY", os.environ.get("SUPABASE_SERVICE_KEY", ""))
os.environ.setdefault("JWT_SECRET", "unused-by-backfill-scripts")

from supabase import create_client  # noqa: E402

from app.services.matching import run_matching_for_user  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("rescore_matches")
_ZEROABLE = ("new", "viewed")


def _user_ids(sb, user_id: str | None) -> list[str]:
    if user_id:
        return [user_id]
    rows = sb.table("cvs").select("user_id").eq("is_primary", True).not_.is_("embedding", "null").execute().data or []
    return sorted({str(r["user_id"]) for r in rows})


def _row(m: dict) -> dict:
    keys = ("vector_score", "skill_score", "bonus_score", "experience_score",
            "location_score", "recency_score", "matched_skills", "missing_skills", "explanation")
    out = {k: m.get(k) for k in keys}
    out["score"] = m["final_score"]
    return out


async def rescore_user(sb, uid: str, apply: bool) -> tuple[int, int]:
    fresh = {str(m["job_id"]): m for m in await run_matching_for_user(uid, sb, limit=500, min_score=0.0)}
    existing = sb.table("matches").select("job_id, status, score").eq("user_id", uid).execute().data or []
    updated = zeroed = 0
    for row in existing:
        jid = str(row["job_id"])
        if jid in fresh:
            updated += 1
            if apply:
                sb.table("matches").update(_row(fresh[jid])).eq("user_id", uid).eq("job_id", jid).execute()
        elif row.get("status") in _ZEROABLE and float(row.get("score") or 0) > 0:
            zeroed += 1
            if apply:
                sb.table("matches").update({"score": 0}).eq("user_id", uid).eq("job_id", jid).execute()
    return updated, zeroed


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user-id")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if not (args.user_id or args.all):
        ap.error("pass --user-id <uuid> or --all")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    for uid in _user_ids(sb, args.user_id):
        try:
            u, z = await rescore_user(sb, uid, args.apply)
            log.info("%s user=%s rescored=%d zeroed=%d", "APPLIED" if args.apply else "DRY", uid, u, z)
        except Exception as exc:
            log.warning("user=%s failed: %s", uid, exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
