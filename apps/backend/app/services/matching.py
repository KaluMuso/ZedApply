"""Job matching — delegates to Supabase RPC for hybrid scoring."""
from datetime import datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from supabase import Client
from app.core.tier_gating import UNLIMITED_MATCHES, get_effective_match_limit, normalize_tier
from app.services.match_explanation import build_match_explanation
from app.services.non_job_listing import job_row_is_non_job
from app.services.role_relevance import role_title_relevance
from app.services.skill_gate import filter_rows_by_skill_gate
from app.services.placement_matching import apply_placement_boost, user_is_institution_student

# Rows visible in /matches feeds (excludes user-dismissed).
_MATCH_ACTIVE_STATUSES = ("new", "viewed", "applied", "saved")

# Delivery quota resets on calendar month boundaries in Zambia (matches page copy).
_DELIVERY_TZ = ZoneInfo("Africa/Lusaka")


# Phase 2 Initiative #4 — preference-aware re-rank weights.
# Caps are intentionally small. Preferences are a tie-breaker, not a
# replacement for the vector + skill scoring. Bonus is capped at
# PREFERENCE_BONUS_CAP so a perfect-preference job can move past a
# slightly-better-fit-on-skills job, but a poor-fit-on-skills job
# can't win on preferences alone.
# Target-role fit is the strongest preference signal (fuzzy token match via
# role_relevance.py, scaled by relevance 0..1); cap raised 6 -> 9 to fit it.
PREFERENCE_BONUS_CAP = 9.0
ROLE_BONUS = 6.0
SALARY_BONUS = 1.5
ARRANGEMENT_BONUS = 1.5
REGION_BONUS = 1.0


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def _delivery_month_start(now: datetime | None = None) -> datetime:
    """Start of the current calendar month in Africa/Lusaka, as UTC."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    local = current.astimezone(_DELIVERY_TZ)
    month_start_local = local.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    return month_start_local.astimezone(timezone.utc)


async def get_user_tier_limit(user_id: str, supabase: Client) -> tuple[str, int, bool]:
    """Return (tier, monthly quota, active). Quota respects welcome bonus on free."""
    quota = await get_effective_match_limit(user_id, supabase)
    sub_res = (
        supabase.table("subscriptions")
        .select("tier, status")
        .eq("user_id", user_id)
        .single()
        .execute()
    )
    sub = _first_row(sub_res.data)
    if sub:
        tier = sub.get("tier") or "free"
        # A downgraded (cancelled) row on the free tier is just a free user: the
        # expiry cron cancels the row, which must not lock them out of free matches.
        active = sub.get("status") == "active" or normalize_tier(tier) == "free"
    else:
        active = True
        tier = "free"

    user_res = (
        supabase.table("users")
        .select("subscription_tier, subscription_expires_at")
        .eq("id", user_id)
        .single()
        .execute()
    )
    user = _first_row(user_res.data) or {}
    if not sub:
        tier = user.get("subscription_tier") or "free"

    expires = _parse_expiry(user.get("subscription_expires_at"))
    if expires is not None and expires <= datetime.now(timezone.utc):
        # Lapsed plan or ended campaign trial: read-time downgrade to free
        # (quota already resolves to the free limit via get_effective_match_limit)
        # without waiting for the daily cron, but not locked out entirely.
        return "free", quota, True

    if sub:
        return tier, quota, active
    return tier, quota, True


def _parse_expiry(raw: Any) -> datetime | None:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def _billing_period_start(
    user_id: str,
    supabase: Client,
    *,
    now: datetime | None = None,
) -> datetime:
    """Delivery quota window — calendar month in Africa/Lusaka (UTC).

    Aligns ``matches_used`` / feed filters with the matches page \"This month\"
    label. Subscription payment periods (``subscriptions.current_period_*``)
    are separate and not used for delivered-match counting.
    """
    month_start = _delivery_month_start(now)
    # Optional per-user quota reset (campaigns): window = max(month start, override).
    try:
        res = (
            supabase.table("users")
            .select("match_quota_window_start")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        row = _first_row(res.data) or {}
        override = _parse_expiry(row.get("match_quota_window_start"))
        if override is not None and override > month_start:
            return override
    except Exception:  # never let the reset hint break quota accounting
        pass
    return month_start


async def match_rpc_limit_for_user(
    user_id: str, supabase: Client, requested: int
) -> int:
    """Cap RPC/store volume to remaining monthly delivery quota."""
    _, remaining = await check_match_quota(user_id, supabase)
    _, quota, active = await get_user_tier_limit(user_id, supabase)
    if not active or remaining <= 0:
        return 0
    if quota >= UNLIMITED_MATCHES:
        return requested
    return min(requested, remaining)


async def backfill_match_credits(user_id: str, supabase: Client) -> list[str]:
    """Credit top uncredited rows up to remaining quota (repairs legacy rows)."""
    _, remaining = await check_match_quota(user_id, supabase)
    if remaining <= 0:
        return []
    pending = (
        supabase.table("matches")
        .select("job_id")
        .eq("user_id", user_id)
        .in_("status", list(_MATCH_ACTIVE_STATUSES))
        .is_("credited_at", "null")
        .order("score", desc=True)
        .limit(remaining)
        .execute()
    )
    job_ids = [
        str(row["job_id"])
        for row in (pending.data or [])
        if isinstance(row, dict) and row.get("job_id")
    ]
    if not job_ids:
        return []
    return await credit_matches_for_cycle(user_id, job_ids, supabase)


async def fetch_delivered_match_rows(
    user_id: str,
    supabase: Client,
    *,
    min_score: float = 50.0,
    limit: int = 50,
    batch_run_id: str | None = None,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    """Delivered matches (credited_at set) whose job is still accepting
    applications. Crediting stays month-scoped for quota purposes, but a
    delivered match remains visible until its job closes (plus the standard
    grace window) — not only for the calendar month it was credited in."""
    from app.services.job_visibility import include_in_default_feed

    # Fetch a wider window so closed-job matches don't starve open ones
    # out of the score-ordered page before the visibility filter runs.
    window = limit if include_archived else max(limit, min(limit * 3, 300))
    query = (
        supabase.table("matches")
        .select("*, jobs(*, companies(slug), job_skills(skills(name)))")
        .eq("user_id", user_id)
        .in_("status", list(_MATCH_ACTIVE_STATUSES))
        .not_.is_("credited_at", "null")
        .gte("score", min_score)
        .order("score", desc=True)
        .limit(window)
    )
    if batch_run_id:
        query = query.eq("batch_run_id", batch_run_id)
    result = query.execute()
    rows = list(result.data or [])
    if include_archived:
        gated = filter_rows_by_skill_gate(rows)
        return [r for r in gated if not job_row_is_non_job(r.get("jobs"))][:limit]
    visible = [
        row
        for row in filter_rows_by_skill_gate(rows)
        if isinstance(row.get("jobs"), dict)
        and include_in_default_feed(row["jobs"], include_archived=False)
        and not job_row_is_non_job(row["jobs"])
    ]
    return visible[:limit]


async def get_credited_match_count(
    user_id: str,
    supabase: Client,
    *,
    now: datetime | None = None,
) -> int:
    period_start = await _billing_period_start(user_id, supabase, now=now)
    query = (
        supabase.table("matches")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .in_("status", list(_MATCH_ACTIVE_STATUSES))
        .gte("credited_at", period_start.isoformat())
    )
    result = query.execute()
    if result.count is not None:
        return int(result.count)
    fallback = (
        supabase.table("matches")
        .select("id")
        .eq("user_id", user_id)
        .in_("status", list(_MATCH_ACTIVE_STATUSES))
        .gte("credited_at", period_start.isoformat())
        .limit(1000)
        .execute()
    )
    return len(fallback.data or [])


def _normalize_listing_token(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(str(value).lower().split())


def listing_dedupe_key(job: dict[str, Any]) -> str:
    """Collapse duplicate ingest rows that represent the same real-world listing."""
    for field in ("apply_url", "source_url"):
        raw = str(job.get(field) or "").strip()
        if not raw.lower().startswith("http"):
            continue
        url = raw.split("?", 1)[0].rstrip("/").lower()
        if url:
            return f"url:{url}"
    title = _normalize_listing_token(job.get("title"))
    company = _normalize_listing_token(job.get("company"))
    if title:
        return f"tc:{title}|{company}"
    return f"job:{job.get('id', '')}"


def dedupe_match_rows_by_listing(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the highest-score row per listing when duplicate jobs were ingested."""
    best_by_key: dict[str, dict[str, Any]] = {}
    for row in rows:
        job = row.get("jobs") if isinstance(row.get("jobs"), dict) else {}
        if not job:
            job = {
                "id": row.get("job_id"),
                "title": row.get("job_title"),
                "company": row.get("job_company"),
                "apply_url": row.get("apply_url"),
                "source_url": row.get("source_url"),
            }
        key = listing_dedupe_key(job)
        score = float(row.get("score") or 0)
        prev = best_by_key.get(key)
        if prev is None or score > float(prev.get("score") or 0):
            best_by_key[key] = row
    deduped = list(best_by_key.values())
    deduped.sort(key=lambda r: float(r.get("score") or 0), reverse=True)
    return deduped


def normalize_rpc_match_row(row: dict[str, Any]) -> dict[str, Any]:
    """Map match_jobs_for_user RPC output to persisted match row shape."""
    semantic = float(row.get("semantic_score") or row.get("vector_score") or 0)
    skills = float(row.get("skills_score") or row.get("skill_score") or 0)
    experience = float(row.get("experience_score") or 0)
    location = float(row.get("location_score") or 0)
    recency = float(row.get("recency_score") or 0)
    if location == 0 and recency == 0:
        legacy_bonus = float(row.get("bonus_score") or 0)
        location = legacy_bonus
    final = float(
        row.get("score")
        or row.get("final_score")
        or semantic + skills + experience + location + recency
    )
    matched = list(row.get("matched_skills") or [])
    missing = list(row.get("missing_skills") or [])
    explanation = row.get("explanation") or build_match_explanation(
        semantic_score=semantic,
        skills_score=skills,
        experience_score=experience,
        location_score=location,
        recency_score=recency,
        matched_skills=matched,
        missing_skills=missing,
    )
    return {
        "job_id": row["job_id"],
        "final_score": final,
        "vector_score": semantic,
        "skill_score": skills,
        "bonus_score": location + recency,
        "experience_score": experience,
        "location_score": location,
        "recency_score": recency,
        "semantic_score": semantic,
        "skills_score": skills,
        "matched_skills": matched,
        "missing_skills": missing,
        "explanation": explanation,
        # Migration 192: explainability counts straight from the RPC.
        "skills_matched_count": row.get("skills_matched_count"),
        "job_skills_total": row.get("job_skills_total"),
    }


async def run_matching_for_user(
    user_id: str, supabase: Client, limit: int = 50, min_score: float = 50.0
) -> list[dict]:
    """Execute hybrid matching via the match_jobs_for_user() RPC function.

    The RPC hard-floors stored rows at score 35 (migration 060). Callers pass
    min_score (default 50 on HTTP routes) to filter what users see in feeds.
    """
    try:
        result = supabase.rpc(
            "match_jobs_for_user",
            {"p_user_id": user_id, "p_limit": limit, "p_min_score": min_score},
        ).execute()
    except Exception as exc:
        message = str(exc)
        if "no primary CV with embedding" in message.lower():
            raise ValueError("Upload a CV with a completed embedding before matching") from exc
        raise
    
    rows = [normalize_rpc_match_row(row) for row in (result.data or [])]
    job_ids = [r["job_id"] for r in rows if r.get("job_id")]
    jobs_by_id = await fetch_jobs_by_ids(job_ids, supabase)
    for r in rows:
        r["jobs"] = jobs_by_id.get(r["job_id"]) or {}
    rows = dedupe_match_rows_by_listing(rows)
    is_student = await user_is_institution_student(user_id, supabase)
    return apply_placement_boost(rows, is_institution_student=is_student)


async def fetch_jobs_by_ids(job_ids: list[str], supabase: Client) -> dict[str, dict[str, Any]]:
    """Load active job rows keyed by id for RPC match hydration."""
    if not job_ids:
        return {}
    result = (
        supabase.table("jobs")
        .select("*, job_skills(skills(name))")
        .in_("id", job_ids)
        .eq("is_active", True)
        .execute()
    )
    return {
        str(row["id"]): row
        for row in (result.data or [])
        if isinstance(row, dict) and row.get("id")
    }


def apply_preferences_to_match(
    *,
    base_score: float,
    base_bonus: float,
    job: dict[str, Any],
    preferences: Optional[dict[str, Any]],
) -> tuple[float, float, Optional[str]]:
    """Re-rank one match row by the user's job-search preferences.

    Returns (adjusted_score, adjusted_bonus, human_explanation_or_None).
    The adjustment is additive bonus, capped at PREFERENCE_BONUS_CAP, and
    the returned score is clamped to [0, 100]. When preferences is None
    or empty, returns (base_score, base_bonus, None) unchanged.

    The signals we look at (all soft, all summable up to the cap):
      - target_roles: does any role in the user's list appear in the
        job title? Case-insensitive substring match.
      - salary_min/max: does the job's salary band overlap the user's
        desired range? Either side may be missing — we only fire the
        bonus when both sides have *something* to compare.
      - preferred_work_arrangement: matches job.work_arrangement.
        'any' on the user side is a wildcard.
      - acceptable_regions: does the job location include any of the
        user's regions?
    """
    if not preferences:
        return base_score, base_bonus, None

    bonus = 0.0
    notes: list[str] = []

    target_roles = preferences.get("target_roles") or []
    relevance, matched_role = role_title_relevance(job.get("title"), target_roles)
    if relevance > 0 and matched_role:
        bonus += ROLE_BONUS * relevance
        notes.append(f"target role match ({matched_role})")

    arrangement = preferences.get("preferred_work_arrangement")
    if arrangement and arrangement != "any":
        job_arrangement = job.get("work_arrangement")
        # The jobs table uses "on_site" while preferences uses "onsite"
        # — handle both spellings so a hyphen difference doesn't break
        # the match.
        normalised = (job_arrangement or "").replace("_", "").lower()
        if normalised == arrangement.replace("_", "").lower():
            bonus += ARRANGEMENT_BONUS
            notes.append(f"{arrangement} arrangement")

    user_min = preferences.get("salary_min")
    user_max = preferences.get("salary_max")
    job_min = job.get("salary_min")
    job_max = job.get("salary_max")
    if (user_min or user_max) and (job_min or job_max):
        # Treat missing bounds as open-ended. Overlap is the
        # cheap-but-correct check: ranges overlap iff
        #   user_lo <= job_hi  AND  job_lo <= user_hi
        user_lo = user_min if user_min is not None else 0
        user_hi = user_max if user_max is not None else float("inf")
        job_lo = job_min if job_min is not None else 0
        job_hi = job_max if job_max is not None else float("inf")
        if user_lo <= job_hi and job_lo <= user_hi:
            bonus += SALARY_BONUS
            notes.append("salary range overlap")

    job_location = (job.get("location") or "").lower()
    acceptable_regions = preferences.get("acceptable_regions") or []
    for region in acceptable_regions:
        if not isinstance(region, str):
            continue
        if not region.strip():
            continue
        if region.lower() in job_location:
            bonus += REGION_BONUS
            notes.append(f"region match ({region})")
            break

    if bonus == 0.0:
        return base_score, base_bonus, None

    capped_bonus = min(bonus, PREFERENCE_BONUS_CAP)
    adjusted_score = max(0.0, min(base_score + capped_bonus, 100.0))
    adjusted_bonus = base_bonus + capped_bonus
    note = "Preferences match: " + ", ".join(notes) + "."
    return adjusted_score, adjusted_bonus, note


async def store_matches(
    user_id: str,
    cv_id: str,
    matches: list[dict],
    supabase: Client,
    *,
    batch_run_id: str | None = None,
    batch_run_at: str | None = None,
) -> int:
    """Upsert match results (handles re-matching after CV updates)."""
    rows = [
        {
            "user_id": user_id,
            "job_id": m["job_id"],
            "cv_id": cv_id,
            "score": m["final_score"],
            "vector_score": m["vector_score"],
            "skill_score": m["skill_score"],
            "bonus_score": m["bonus_score"],
            "experience_score": m.get("experience_score"),
            "location_score": m.get("location_score"),
            "recency_score": m.get("recency_score"),
            "matched_skills": m.get("matched_skills", []),
            "missing_skills": m.get("missing_skills", []),
            "explanation": m.get("explanation"),
            "status": "new",
            **(
                {"batch_run_id": batch_run_id, "batch_run_at": batch_run_at}
                if batch_run_id
                else {}
            ),
        }
        for m in matches
    ]
    if not rows:
        return 0

    dismissed_res = (
        supabase.table("matches")
        .select("job_id")
        .eq("user_id", user_id)
        .eq("status", "dismissed")
        .execute()
    )
    dismissed_job_ids = {
        str(r["job_id"]) for r in (dismissed_res.data or []) if r.get("job_id")
    }
    for row in rows:
        if str(row["job_id"]) in dismissed_job_ids:
            row["status"] = "dismissed"

    result = supabase.table("matches").upsert(rows, on_conflict="user_id,job_id").execute()
    return len(result.data) if result.data else 0


async def credit_matches_for_cycle(
    user_id: str,
    job_ids: list[str],
    supabase: Client,
    *,
    now: datetime | None = None,
) -> list[str]:
    """Mark newly-delivered unique job matches as credited for this month.

    Returns job_ids that received credited_at in this call (empty if none).
    Uses RPC credit_matches_for_cycle for atomic quota enforcement (migration 143).
    """
    unique_job_ids = list(dict.fromkeys([jid for jid in job_ids if jid]))
    if not unique_job_ids:
        return []

    _, quota, active = await get_user_tier_limit(user_id, supabase)
    if not active:
        return []

    effective_quota = quota if quota < UNLIMITED_MATCHES else 99_999
    if effective_quota <= 0:
        return []

    period_start = await _billing_period_start(user_id, supabase, now=now)
    now_iso = (now or datetime.now(timezone.utc)).isoformat()

    rpc_res = supabase.rpc(
        "credit_matches_for_cycle",
        {
            "p_user_id": user_id,
            "p_job_ids": unique_job_ids,
            "p_quota": effective_quota,
            "p_month_start": period_start.isoformat(),
            "p_now": now_iso,
        },
    ).execute()

    return [
        str(row["job_id"])
        for row in (rpc_res.data or [])
        if isinstance(row, dict) and row.get("job_id")
    ]


async def check_match_quota(user_id: str, supabase: Client) -> tuple[bool, int]:
    """Check remaining match quota. Returns (has_quota, remaining).

    Quota is now based on credited unique matches this month, not the
    legacy subscriptions.matches_used refresh counter.
    """
    _, quota, active = await get_user_tier_limit(user_id, supabase)
    if not active:
        return False, 0
    used = await get_credited_match_count(user_id, supabase)
    remaining = max(0, quota - used)
    return remaining > 0, remaining
