"""Skill gate (migrations 192/194) for stored matches, applied at read time.

A job only counts as a match when the user shares at least MIN_SHARED_SKILLS
skills with it, or at least MIN_SHARED_FLOOR skills that also make up
MIN_SHARED_RATIO of the job's listed skills (one shared skill never passes).
``match_jobs_for_user`` v12 enforces this in SQL; stored ``matches`` rows
written before 192 are filtered here instead, computing the counts from
``matches.matched_skills`` and the embedded ``jobs.job_skills`` (no columns).

Generic skills (microsoft office, communication...) never count, on either
side. Saved/applied matches are never hidden.
"""
from __future__ import annotations

from typing import Any, Optional

from app.services.job_hydration import skills_from_job_embed
from app.services.job_skill_text_fallback import GENERIC_SKILL_TERMS, normalize_text

MIN_SHARED_SKILLS = 3
MIN_SHARED_RATIO = 0.30
MIN_SHARED_FLOOR = 2  # 194: the ratio branch needs at least 2 shared skills
# Statuses the user acted on; hiding them would lose their own data.
GATE_EXEMPT_STATUSES = frozenset({"saved", "applied"})


def _distinct_non_generic(names: Any) -> set[str]:
    out: set[str] = set()
    for name in names or []:
        if not isinstance(name, str):
            continue
        norm = normalize_text(name)
        if norm and norm not in GENERIC_SKILL_TERMS:
            out.add(norm)
    return out


def passes_skill_gate(shared: int, job_total: Optional[int]) -> bool:
    """Owner rule (194): >= 3 shared OR (>= 2 shared AND >= 30% of listed skills)."""
    if shared >= MIN_SHARED_SKILLS:
        return True
    if shared >= MIN_SHARED_FLOOR and job_total and job_total > 0:
        return shared >= MIN_SHARED_RATIO * job_total
    return False


def skill_counts_for_row(row: dict[str, Any]) -> tuple[int, Optional[int]]:
    """(skills_matched_count, job_skills_total) for a stored match row.

    ``job_skills_total`` is None when the job has no non-generic job_skills
    (or the embed is missing), mirroring the RPC.
    """
    shared = len(_distinct_non_generic(row.get("matched_skills")))
    job = row.get("jobs") if isinstance(row.get("jobs"), dict) else {}
    listed = _distinct_non_generic(skills_from_job_embed(job)) if job else set()
    return shared, (len(listed) or None)


def stored_row_passes_gate(row: dict[str, Any]) -> bool:
    if row.get("status") in GATE_EXEMPT_STATUSES:
        return True
    shared, total = skill_counts_for_row(row)
    return passes_skill_gate(shared, total)


def filter_rows_by_skill_gate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if stored_row_passes_gate(r)]


def with_skill_counts(row: dict[str, Any]) -> dict[str, Any]:
    """Copy of a stored row carrying skills_matched_count / job_skills_total."""
    if row.get("skills_matched_count") is not None:
        return row
    shared, total = skill_counts_for_row(row)
    return {**row, "skills_matched_count": shared, "job_skills_total": total}
