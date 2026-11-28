"""Re-evaluate pending review-queue jobs and approve the ones that now pass.

Backlog cause: while the batch LLM was failing (retired Gemini model, 429s,
jobs_apply_source_check violations) deep-enrich could not fill descriptions,
skills or apply paths, so rows sat in the admin queue. Once enrichment works,
many rows satisfy the same publish rules ingest uses (compute_review_state)
and can be released without a human opening each one.

Safe by construction: only pending rows (never admin-reviewed), only rows that
fully pass compute_review_state, not past their closing date, not flagged as
junk at ingest, and already embedded. No channel posts, no deletions.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timezone
from typing import Any

from app.services.job_activation import compute_review_state
from app.services.review_queue_cleanup import JUNK_DEACTIVATION_MARKERS

_SELECT = (
    "id, title, description, apply_url, apply_email, contact_phone, closing_date, "
    "application_instructions, deactivation_reason"
)


def _skills_counts(supabase: Any, job_ids: list[str]) -> dict[str, int]:
    rows = supabase.table("job_skills").select("job_id").in_("job_id", job_ids).execute().data or []
    return dict(Counter(str(r["job_id"]) for r in rows if isinstance(r, dict)))


def _not_expired(closing: Any, today: date) -> bool:
    try:
        return date.fromisoformat(str(closing)[:10]) >= today
    except ValueError:
        return False


def evaluate_pending_jobs(supabase: Any, limit: int) -> tuple[int, list[str], Counter]:
    """Return (scanned, eligible_ids, skipped_reason_counts)."""
    rows = [
        r
        for r in (
            supabase.table("jobs")
            .select(_SELECT)
            .eq("is_review_required", True)
            .is_("admin_reviewed_at", "null")
            .not_.is_("embedding", "null")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
            .data
            or []
        )
        if isinstance(r, dict)
    ]
    skipped: Counter = Counter()
    if not rows:
        return 0, [], skipped
    counts = _skills_counts(supabase, [str(r["id"]) for r in rows])
    today = date.today()
    eligible: list[str] = []
    for r in rows:
        deact = str(r.get("deactivation_reason") or "")
        if any(m in deact for m in JUNK_DEACTIVATION_MARKERS):
            skipped["junk_marker"] += 1
            continue
        if r.get("closing_date") and not _not_expired(r["closing_date"], today):
            skipped["expired"] += 1
            continue
        state = compute_review_state(
            apply_url=r.get("apply_url"),
            apply_email=r.get("apply_email"),
            contact_phone=r.get("contact_phone"),
            closing_date=r.get("closing_date"),
            application_instructions=r.get("application_instructions"),
            description=r.get("description") or "",
            skills_count=counts.get(str(r["id"]), 0),
            title=r.get("title"),
        )
        if state.is_review_required:
            skipped[state.review_reason or "still_fails_checks"] += 1
            continue
        eligible.append(str(r["id"]))
    return len(rows), eligible, skipped


def approve_jobs(supabase: Any, job_ids: list[str], admin_id: str) -> int:
    now = datetime.now(timezone.utc).isoformat()
    patch = {
        "is_active": True,
        "is_review_required": False,
        "review_reason": None,
        "admin_review_reason": None,
        "admin_reviewed_at": now,
        "admin_reviewed_by_user_id": admin_id,
        "updated_at": now,
    }
    approved = 0
    for i in range(0, len(job_ids), 100):
        chunk = job_ids[i : i + 100]
        res = (
            supabase.table("jobs")
            .update(patch)
            .in_("id", chunk)
            .eq("is_review_required", True)
            .is_("admin_reviewed_at", "null")
            .execute()
        )
        approved += len(res.data or [])
    return approved
