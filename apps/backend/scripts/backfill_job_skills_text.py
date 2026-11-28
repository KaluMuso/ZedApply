#!/usr/bin/env python3
"""Backfill job_skills for active jobs with none, from title/requirements/description text.

Deterministic (no LLM, no rate limits): matches whole-phrase canonical skill
names and aliases. Safe to re-run; only touches jobs with zero job_skills rows.

    cd apps/backend && python scripts/backfill_job_skills_text.py           # dry run
    cd apps/backend && python scripts/backfill_job_skills_text.py --apply

Requires SUPABASE_URL and SUPABASE_KEY (or SUPABASE_SERVICE_KEY).
"""
from __future__ import annotations

import argparse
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

from app.services.job_skill_text_fallback import (  # noqa: E402
    attach_text_fallback_skills,
    extract_skill_ids,
    load_vocabulary,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("backfill_job_skills_text")


def _jobs_with_skills(sb) -> set[str]:
    ids: set[str] = set()
    start = 0
    while True:
        rows = sb.table("job_skills").select("job_id").range(start, start + 999).execute().data or []
        ids.update(str(r["job_id"]) for r in rows if r.get("job_id"))
        if len(rows) < 1000:
            return ids
        start += 1000


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write job_skills rows")
    args = ap.parse_args()
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    vocab = load_vocabulary(sb)
    with_skills = _jobs_with_skills(sb)
    log.info("vocabulary=%d terms, jobs already with skills=%d", len(vocab), len(with_skills))
    scanned = linked = jobs_hit = 0
    start = 0
    while True:
        rows = (
            sb.table("jobs")
            .select("id, title, description, requirements")
            .eq("is_active", True)
            .order("id")
            .range(start, start + 499)
            .execute()
            .data
            or []
        )
        for job in rows:
            if str(job["id"]) in with_skills:
                continue
            scanned += 1
            kwargs = dict(
                title=job.get("title"),
                description=job.get("description"),
                requirements=job.get("requirements"),
            )
            if args.apply:
                n = attach_text_fallback_skills(sb, str(job["id"]), vocab=vocab, **kwargs)
            else:
                n = len(extract_skill_ids(vocab, **kwargs))
            if n:
                jobs_hit += 1
                linked += n
        if len(rows) < 500:
            break
        start += 500
    log.info(
        "%s: scanned %d skill-less jobs, %d got skills, %d links",
        "APPLIED" if args.apply else "DRY RUN", scanned, jobs_hit, linked,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
