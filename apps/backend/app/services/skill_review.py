"""Skills canonicalization review — suggestions, merge, dismiss.

Backs GET/POST /admin/skills/review-queue|merge|dismiss (admin_skills.py).

Suggestions come from the pg_trgm-powered skill_review_queue RPC
(migration 180). When the RPC is unavailable (migration not applied yet,
pg_trgm missing) we fall back to Python-side cosine over skills.embedding
so the queue still works, just slower and vector-only.

Merging repoints job_skills + user_skills rows from the candidate to the
canonical target (upsert-safe: candidate rows that would collide with an
existing target row are deleted first — both tables have composite PKs),
records the candidate name as a skill_alias, and stamps
skills.canonical_of + merged_at so skill_resolver's canonical walk picks
the merge up for all future writes.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

REVIEW_QUEUE_LIMIT = 20
TRGM_SUGGEST_THRESHOLD = 0.45
# Embedding cosine floor for the fallback path. Below skill_resolver's
# merge threshold (0.72 auto-merges); suggestions are human-reviewed so
# a slightly wider net is fine — but 0.75 keeps obvious noise out.
VECTOR_SUGGEST_THRESHOLD = 0.75
_FALLBACK_CANDIDATES = 40
_FALLBACK_POOL = 400


def _count_refs(supabase: Any, skill_id: str) -> int:
    """job_skills + user_skills rows referencing the skill."""
    total = 0
    for table, col in (("job_skills", "job_id"), ("user_skills", "user_id")):
        try:
            res = (
                supabase.table(table)
                .select(col, count="exact")
                .eq("skill_id", skill_id)
                .execute()
            )
            total += res.count if res.count is not None else len(res.data or [])
        except Exception:
            logger.warning("occurrence count failed table=%s", table, exc_info=True)
    return total


def _parse_embedding(value: Any) -> list[float] | None:
    """skills.embedding as floats — PostgREST may return list or '[…]' str."""
    if isinstance(value, list):
        return [float(v) for v in value]
    if isinstance(value, str) and value.startswith("["):
        try:
            return [float(v) for v in value[1:-1].split(",") if v.strip()]
        except ValueError:
            return None
    return None


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _dismissed_ids(supabase: Any) -> set[str]:
    try:
        res = supabase.table("skill_review_dismissals").select("skill_id").execute()
        return {str(r["skill_id"]) for r in res.data or []}
    except Exception:
        # Table may not exist yet (migration 180 pending) — empty set.
        logger.warning("dismissals read failed", exc_info=True)
        return set()


def _fallback_embedding_queue(supabase: Any, limit: int) -> list[dict[str, Any]]:
    """Vector-only suggestions when the trgm RPC is unavailable."""
    candidates = (
        supabase.table("skills")
        .select("id, name, embedding")
        .is_("canonical_of", "null")
        .is_("merged_at", "null")
        .order("created_at", desc=True)
        .limit(_FALLBACK_CANDIDATES)
        .execute()
    ).data or []
    pool = (
        supabase.table("skills")
        .select("id, name, embedding")
        .is_("merged_at", "null")
        .not_.is_("embedding", "null")
        .limit(_FALLBACK_POOL)
        .execute()
    ).data or []
    dismissed = _dismissed_ids(supabase)

    parsed_pool = [
        (str(row["id"]), str(row["name"]), emb)
        for row in pool
        if (emb := _parse_embedding(row.get("embedding"))) is not None
    ]
    out: list[dict[str, Any]] = []
    for cand in candidates:
        cid = str(cand["id"])
        if cid in dismissed:
            continue
        cand_emb = _parse_embedding(cand.get("embedding"))
        if cand_emb is None:
            continue
        best_sim, best = 0.0, None
        for pid, pname, pemb in parsed_pool:
            if pid == cid:
                continue
            sim = _cosine(cand_emb, pemb)
            if sim > best_sim:
                best_sim, best = sim, (pid, pname)
        if best is None or best_sim < VECTOR_SUGGEST_THRESHOLD:
            continue
        out.append(
            {
                "candidate_id": cid,
                "candidate_name": str(cand["name"]),
                "suggested_id": best[0],
                "suggested_name": best[1],
                "similarity": round(best_sim, 4),
                "occurrences": _count_refs(supabase, cid),
                "method": "embedding",
            }
        )
    out.sort(key=lambda r: r["similarity"], reverse=True)
    return out[:limit]


def list_review_suggestions(
    supabase: Any, limit: int = REVIEW_QUEUE_LIMIT
) -> list[dict[str, Any]]:
    """Duplicate-skill suggestions: trgm RPC first, embedding fallback."""
    try:
        res = supabase.rpc(
            "skill_review_queue",
            {"max_rows": limit, "sim_threshold": TRGM_SUGGEST_THRESHOLD},
        ).execute()
        return [
            {
                "candidate_id": str(row["candidate_id"]),
                "candidate_name": str(row["candidate_name"]),
                "suggested_id": str(row["suggested_id"]),
                "suggested_name": str(row["suggested_name"]),
                "similarity": float(row["similarity"]),
                "occurrences": int(row.get("occurrences") or 0),
                "method": "trgm",
            }
            for row in res.data or []
        ]
    except Exception:
        logger.warning(
            "skill_review_queue RPC failed — falling back to embeddings",
            exc_info=True,
        )
    return _fallback_embedding_queue(supabase, limit)


def _get_skill(supabase: Any, skill_id: str) -> dict[str, Any] | None:
    res = (
        supabase.table("skills")
        .select("id, name, canonical_of, merged_at")
        .eq("id", skill_id)
        .limit(1)
        .execute()
    )
    return (res.data or [None])[0]


def _repoint_refs(
    supabase: Any, table: str, key_col: str, candidate_id: str, into_id: str
) -> tuple[int, int]:
    """Repoint `table`.skill_id candidate→into; dedupe composite-PK clashes.

    Returns (moved, deduped). Rows whose (key_col, into_id) already exists
    are deleted (the reference is already covered by the target skill).
    """
    cand_keys = {
        r[key_col]
        for r in (
            supabase.table(table)
            .select(key_col)
            .eq("skill_id", candidate_id)
            .execute()
        ).data
        or []
    }
    if not cand_keys:
        return 0, 0
    target_keys = {
        r[key_col]
        for r in (
            supabase.table(table).select(key_col).eq("skill_id", into_id).execute()
        ).data
        or []
    }
    dup_keys = sorted(cand_keys & target_keys)
    if dup_keys:
        supabase.table(table).delete().eq("skill_id", candidate_id).in_(
            key_col, dup_keys
        ).execute()
    moved = len(cand_keys) - len(dup_keys)
    if moved:
        supabase.table(table).update({"skill_id": into_id}).eq(
            "skill_id", candidate_id
        ).execute()
    return moved, len(dup_keys)


def merge_candidate(
    supabase: Any, candidate_id: str, into_id: str
) -> dict[str, Any]:
    """Merge candidate into a canonical skill.

    Raises LookupError when either skill is missing, ValueError on
    self-merge or merging into an already-merged row.
    """
    if candidate_id == into_id:
        raise ValueError("Cannot merge a skill into itself")
    candidate = _get_skill(supabase, candidate_id)
    if candidate is None:
        raise LookupError("candidate skill not found")
    target = _get_skill(supabase, into_id)
    if target is None:
        raise LookupError("target skill not found")
    if candidate.get("merged_at") or candidate.get("canonical_of"):
        raise ValueError("Candidate skill is already merged")
    if target.get("merged_at") or target.get("canonical_of"):
        raise ValueError("Target skill is itself merged — merge into its canonical")

    jobs_moved, jobs_deduped = _repoint_refs(
        supabase, "job_skills", "job_id", candidate_id, into_id
    )
    users_moved, users_deduped = _repoint_refs(
        supabase, "user_skills", "user_id", candidate_id, into_id
    )

    alias = str(candidate.get("name") or "").strip().lower()
    if alias:
        try:
            supabase.table("skill_aliases").upsert(
                {"alias": alias, "skill_id": into_id},
                on_conflict="alias",
            ).execute()
        except Exception:
            # Alias is a nice-to-have (resolver Pass 1 also finds the
            # canonical via canonical_of) — never fail the merge on it.
            logger.warning("alias upsert failed for %r", alias, exc_info=True)

    supabase.table("skills").update(
        {
            "canonical_of": into_id,
            "merged_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("id", candidate_id).execute()

    return {
        "candidate_id": candidate_id,
        "into_id": into_id,
        "job_skills_moved": jobs_moved,
        "job_skills_deduped": jobs_deduped,
        "user_skills_moved": users_moved,
        "user_skills_deduped": users_deduped,
        "alias_added": alias,
    }


def dismiss_candidate(supabase: Any, candidate_id: str) -> dict[str, Any]:
    """Keep the candidate as its own canonical; drop it from the queue.

    Raises LookupError when the skill doesn't exist. skills.merged_at
    stays NULL — the row simply stops appearing in review suggestions.
    """
    if _get_skill(supabase, candidate_id) is None:
        raise LookupError("candidate skill not found")
    supabase.table("skill_review_dismissals").upsert(
        {
            "skill_id": candidate_id,
            "dismissed_at": datetime.now(timezone.utc).isoformat(),
        },
        on_conflict="skill_id",
    ).execute()
    return {"candidate_id": candidate_id, "dismissed": True}
