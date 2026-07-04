#!/usr/bin/env python3
"""Backfill content-quality review flags for already-published jobs.

The thin_content / insufficient_skills gates (job_activation.py) apply at
ingest/edit time only, so the ~196 active jobs published before the gates
never got flagged. This script queues them for admin review WITHOUT
deactivating them (same behavior as the ingest gate: quality-only failures
stay live).

Deliberately NOT run automatically — it grows the admin review queue by a
few hundred rows. Dry-run is the default; pass --apply to write.

Usage (from apps/backend with .env loaded):
  python3 scripts/backfill_thin_content_review.py [--limit N] [--apply]

Requires SUPABASE_URL, SUPABASE_KEY.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.config import get_settings  # noqa: E402
from app.services.job_activation import (  # noqa: E402
    QUALITY_REVIEW_REASONS,
    compute_review_state,
)
from supabase import create_client  # noqa: E402

PAGE_SIZE = 500


def _skills_count(row: dict) -> int | None:
    """Embedded job_skills(count) → int, or None when unavailable."""
    embedded = row.get("job_skills")
    if isinstance(embedded, list) and embedded and isinstance(embedded[0], dict):
        count = embedded[0].get("count")
        if isinstance(count, int):
            return count
    return None


def run(*, limit: int | None, apply: bool) -> None:
    settings = get_settings()
    supabase = create_client(settings.supabase_url, settings.supabase_key)

    flagged = 0
    scanned = 0
    offset = 0
    while True:
        query = (
            supabase.table("jobs")
            .select(
                "id, title, description, apply_url, apply_email, contact_phone, "
                "closing_date, admin_published, application_instructions, "
                "job_skills(count)"
            )
            .eq("is_active", True)
            .eq("is_review_required", False)
            .is_("admin_reviewed_at", "null")
            .order("created_at", desc=True)
            .range(offset, offset + PAGE_SIZE - 1)
        )
        rows = query.execute().data or []
        if not rows:
            break

        for row in rows:
            scanned += 1
            review = compute_review_state(
                apply_url=row.get("apply_url"),
                apply_email=row.get("apply_email"),
                contact_phone=row.get("contact_phone"),
                closing_date=row.get("closing_date"),
                application_instructions=row.get("application_instructions"),
                admin_published=row.get("admin_published"),
                description=row.get("description") or "",
                skills_count=_skills_count(row),
            )
            # Quality-only failures: apply path + deadline are fine, content
            # is thin. Anything else (e.g. no_apply_path on a grandfathered
            # row) is out of scope for this backfill.
            if not review.is_review_required:
                continue
            if review.review_reason not in QUALITY_REVIEW_REASONS:
                continue

            flagged += 1
            print(
                f"{'FLAG' if apply else 'would flag'} {row['id']} "
                f"[{review.admin_review_reason}] {str(row.get('title'))[:60]!r}"
            )
            if apply:
                supabase.table("jobs").update(
                    {
                        "is_review_required": True,
                        "review_reason": review.review_reason,
                        "admin_review_reason": review.admin_review_reason,
                        # is_active untouched — job stays live while queued.
                    }
                ).eq("id", row["id"]).execute()

            if limit and flagged >= limit:
                break
        if limit and flagged >= limit:
            break
        if len(rows) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    mode = "applied" if apply else "dry-run (pass --apply to write)"
    print(f"\nScanned {scanned} active jobs; {flagged} flagged — {mode}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None, help="Stop after N flags")
    parser.add_argument(
        "--apply", action="store_true", help="Write changes (default: dry run)"
    )
    args = parser.parse_args()
    run(limit=args.limit, apply=args.apply)
