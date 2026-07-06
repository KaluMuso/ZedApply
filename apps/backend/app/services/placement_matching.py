"""Placement-type scoring boost and cohort batch matching for institution students."""
from __future__ import annotations

import logging
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)

PLACEMENT_BONUS_CAP = 8.0
_PLACEMENT_EMPLOYMENT_TYPES = frozenset({
    "apprenticeship",
    "internship",
    "industrial_attachment",
})
_TYPE_BONUSES: dict[str, float] = {
    "apprenticeship": 8.0,
    "internship": 6.0,
    "industrial_attachment": 5.0,
}

PLACEMENT_EMPLOYMENT_TYPES = frozenset({
    "internship",
    "apprenticeship",
    "industrial_attachment",
    "graduate_placement",
    "part_time",
    "temporary",
})

STUDENT_BONUS = 5.0


def match_row_score(row: dict[str, Any]) -> float:
    """Score of a match row regardless of origin.

    Rows from run_matching_for_user (normalize_rpc_match_row) carry
    ``final_score``; rows read back from the matches table carry ``score``.
    Reading only ``score`` silently returned 0.0 for RPC rows, which broke
    placement ranking/truncation — always go through this helper.
    """
    value = row.get("final_score")
    if value is None:
        value = row.get("score")
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


async def user_is_institution_student(user_id: str, supabase: Client) -> bool:
    # The placement boost is an optional enhancement on top of core matching.
    # A failure here (e.g. institution_members missing on an environment that
    # hasn't applied the skills-pipeline migrations) must not break matching —
    # this exact failure took nightly batch matching down for every user
    # between 2026-06-25 and 2026-07-02.
    try:
        res = (
            supabase.table("institution_members")
            .select("id")
            .eq("user_id", user_id)
            .eq("role", "student")
            .eq("status", "active")
            .limit(1)
            .execute()
        )
    except Exception:
        logger.warning(
            "institution_members lookup failed for user=%s; skipping placement boost",
            user_id,
            exc_info=True,
        )
        return False
    return bool(res.data)


def apply_placement_boost(
    rows: list[dict[str, Any]],
    *,
    is_institution_student: bool,
) -> list[dict[str, Any]]:
    """Re-rank match rows for placement-type jobs when user is a cohort student."""
    if not is_institution_student or not rows:
        return rows

    adjusted: list[dict[str, Any]] = []
    for row in rows:
        job = row.get("jobs") if isinstance(row.get("jobs"), dict) else {}
        et = str(job.get("employment_type") or "").lower()
        bonus = _TYPE_BONUSES.get(et, 0.0)
        if bonus <= 0:
            adjusted.append(row)
            continue
        capped = min(bonus, PLACEMENT_BONUS_CAP)
        new_score = min(100.0, float(row.get("final_score") or 0) + capped)
        new_bonus = float(row.get("bonus_score") or 0) + capped
        patched = dict(row)
        patched["final_score"] = new_score
        patched["bonus_score"] = new_bonus
        note = f"placement boost (+{capped:.0f} for {et.replace('_', ' ')})"
        existing = str(patched.get("explanation") or "")
        patched["explanation"] = f"{existing} {note}".strip() if existing else note
        adjusted.append(patched)

    adjusted.sort(key=lambda r: float(r.get("final_score") or 0), reverse=True)
    return adjusted


async def run_placement_matching_for_user(
    user_id: str,
    cv_id: str,
    supabase: Client,
    *,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Run standard RPC then filter/rank for placement-type jobs."""
    from app.services.matching import run_matching_for_user

    rpc_limit = min(limit * 3, 100)
    raw_matches = await run_matching_for_user(user_id, supabase, limit=rpc_limit)

    job_ids = [str(m["job_id"]) for m in raw_matches if m.get("job_id")]
    if not job_ids:
        return []

    jobs_res = (
        supabase.table("jobs")
        .select("id, employment_type, title")
        .in_("id", job_ids)
        .execute()
    )
    type_by_id = {
        str(j["id"]): j.get("employment_type")
        for j in (jobs_res.data or [])
    }

    filtered: list[dict[str, Any]] = []
    for match in raw_matches:
        jid = str(match.get("job_id", ""))
        et = type_by_id.get(jid)
        if et and et not in PLACEMENT_EMPLOYMENT_TYPES:
            continue
        score = match_row_score(match)
        if et in {"apprenticeship", "internship", "industrial_attachment"}:
            score = min(100.0, score + STUDENT_BONUS)
            # Keep both keys in sync: store_matches persists final_score,
            # feed sorting reads score.
            match = {**match, "score": score, "final_score": score}
        filtered.append(match)

    filtered.sort(key=match_row_score, reverse=True)
    return filtered[:limit]


async def store_placement_matches(
    user_id: str,
    cv_id: str,
    matches: list[dict[str, Any]],
    supabase: Client,
    *,
    batch_run_id: str | None = None,
    batch_run_at: str | None = None,
) -> int:
    """Persist filtered placement matches."""
    from app.services.matching import store_matches

    return await store_matches(
        user_id,
        cv_id,
        matches,
        supabase,
        batch_run_id=batch_run_id,
        batch_run_at=batch_run_at,
    )
