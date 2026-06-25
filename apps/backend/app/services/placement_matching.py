"""Apprenticeship-focused matching for cohort students."""
from __future__ import annotations

import logging
from typing import Any

from supabase import Client

from app.services.matching import run_matching_for_user, store_matches

logger = logging.getLogger(__name__)

PLACEMENT_EMPLOYMENT_TYPES = frozenset({
    "internship",
    "apprenticeship",
    "industrial_attachment",
    "graduate_placement",
    "part_time",
    "temporary",
})

STUDENT_BONUS = 5.0


async def run_placement_matching_for_user(
    user_id: str,
    cv_id: str,
    supabase: Client,
    *,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Run standard RPC then filter/rank for placement-type jobs."""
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
        score = float(match.get("score") or 0)
        if et in {"apprenticeship", "internship", "industrial_attachment"}:
            score = min(100.0, score + STUDENT_BONUS)
            match = {**match, "score": score}
        filtered.append(match)

    filtered.sort(key=lambda m: float(m.get("score") or 0), reverse=True)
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
    return await store_matches(
        user_id,
        cv_id,
        matches,
        supabase,
        batch_run_id=batch_run_id,
        batch_run_at=batch_run_at,
    )
