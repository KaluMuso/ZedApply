"""App-layer placement-type scoring boost for institution students.

Does NOT change RPC matching weights (invariant). Adds up to PLACEMENT_BONUS_CAP
points for apprenticeship, internship, and industrial attachment listings when
the user is an active institution student.
"""
from __future__ import annotations

from typing import Any

from supabase import Client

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


async def user_is_institution_student(user_id: str, supabase: Client) -> bool:
    res = (
        supabase.table("institution_members")
        .select("id")
        .eq("user_id", user_id)
        .eq("role", "student")
        .eq("status", "active")
        .limit(1)
        .execute()
    )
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
