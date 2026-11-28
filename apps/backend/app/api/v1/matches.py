"""Matching routes."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Header,
    Query,
    Request,
    Response,
)
from pydantic import BaseModel
from app.core.config import Settings, get_settings
from app.core.deps import (
    get_supabase,
    get_current_user_id,
    get_current_user,
    is_superadmin,
)
from app.core.tier_gating import (
    FEATURE_MATCH_TAILORED_CV,
    verify_tier_access,
)
from app.services.cv_generator import generate_tailored_cv_for_match
from app.services.job_hydration import skills_from_job_embed
from app.services.non_job_listing import job_row_is_non_job
from app.services.skill_gate import filter_rows_by_skill_gate, with_skill_counts
from app.core.rate_limit import limiter
from app.schemas.match_feedback import (
    VALID_DISMISS_REASONS,
    MatchDismissRequest,
    MatchDismissResponse,
)
from app.schemas.matching import (
    MatchResult,
    MatchList,
    MatchRefreshResponse,
    CronTickResponse,
    NotificationDigestResponse,
)
from app.services.batch_matching import (
    fetch_cached_batch_matches,
    get_latest_batch_for_user,
    run_on_demand_match_for_user,
)
from app.schemas.jobs import Job
from app.services.matching import (
    _MATCH_ACTIVE_STATUSES,
    apply_preferences_to_match,
    backfill_match_credits,
    check_match_quota,
    credit_matches_for_cycle,
    dedupe_match_rows_by_listing,
    fetch_delivered_match_rows,
    fetch_jobs_by_ids,
    get_credited_match_count,  # noqa: F401  -- patch point for tests
    get_user_tier_limit,
    run_matching_for_user,
    store_matches,
)
from app.services.match_quota import (
    assert_match_delivery_quota,
    build_match_quota_snapshot,
)
from app.services.daily_digest import (
    _fetch_sent_job_ids,
    record_digest_notifications,
)
from app.services.email import send_match_digest_email
from app.services.notification_channels import (
    alerts_not_muted,
    wants_email_digest,
    wants_whatsapp_digest,
)
from app.services.quiet_hours import user_in_quiet_hours
from app.services.whatsapp import send_match_digest
from app.services.notifications import notify_high_match_web_pushes
from app.services.job_visibility import include_in_default_feed
from app.lib.offload import offload_event_loop

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/matches", tags=["Matching"])

# RPC match_jobs_for_user (migration 060, retuned 178) stores rows with
# score >= 35. Display floor recalibrated to 45 with migration 178's honest
# point economy (skills 25 / experience 10 + semantic gate) — see config
# min_match_score for the measurement rationale.
_MATCH_RPC_STORE_FLOOR = 35
_MATCH_API_DISPLAY_MIN_SCORE = 45

_AUTO_MATCH_CADENCE_HOURS: dict[str, int | None] = {
    "free": None,
    "starter": 24,
    "professional": 12,
    "super_standard": 12,
}

# Maximum lookback for the digest window. We look back to the user's
# last_notification_at (so they catch up after a missed run) but cap at
# this value to avoid surfacing very stale matches.
_DIGEST_LOOKBACK_MAX = timedelta(days=7)


def _require_ingest_header(
    settings: Settings,
    ingest_api_key: str | None,
    x_ingest_api_key: str | None,
) -> None:
    supplied = ingest_api_key or x_ingest_api_key
    if not settings.ingest_api_key or supplied != settings.ingest_api_key:
        raise HTTPException(status_code=401, detail="Invalid ingest API key")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _channels(row: dict) -> dict[str, bool]:
    raw = row.get("notification_channels")
    if isinstance(raw, dict):
        return {
            "whatsapp": bool(raw.get("whatsapp", True)),
            "email": bool(raw.get("email", True)),
        }
    return {"whatsapp": True, "email": True}


def _row_needs_auto_match(row: dict, now: datetime) -> bool:
    if row.get("auto_match_enabled") is False:
        return False
    tier = row.get("subscription_tier") or "free"
    hours = _AUTO_MATCH_CADENCE_HOURS.get(tier)
    if hours is None:
        return False
    last = _parse_dt(row.get("last_auto_match_at"))
    return last is None or last <= now - timedelta(hours=hours)


def _notification_due(row: dict, now: datetime) -> bool:
    last = _parse_dt(row.get("last_notification_at"))
    # Relaxed to 22h to avoid jitter/skips if a 23h or 24h external cron fires slightly early
    return last is None or last <= now - timedelta(hours=22)


def _digest_lookback_start(row: dict, now: datetime) -> datetime:
    """Earliest credited_at that a digest run should consider for this user.

    We look back to the user's last_notification_at so users catch up
    after a missed run (quiet hours blocked the send, WAHA was down,
    tier briefly flipped to free, etc.). Capped at _DIGEST_LOOKBACK_MAX
    to keep stale matches out.
    """
    last_notif = _parse_dt(row.get("last_notification_at"))
    floor = now - _DIGEST_LOOKBACK_MAX
    if last_notif is None:
        return floor
    return max(last_notif, floor)


def _is_paid_tier_for_premium_llm(tier: str | None) -> bool:
    """PR V: any tier other than 'free' is eligible for the premium LLM.

    Centralised so PR V.5 (cover letter) and any future caller share the
    same gate. Kept liberal — we don't differentiate Starter vs Professional
    vs Super Standard for premium-model access today; that tuning can
    happen later by reading tier_config flags.
    """
    return (tier or "free").strip().lower() != "free"


async def _load_user_preferences(user_id: str, supabase) -> dict | None:
    try:
        pref_res = (
            supabase.table("user_preferences")
            .select(
                "target_roles, salary_min, salary_max, salary_frequency, "
                "preferred_work_arrangement, acceptable_regions"
            )
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if pref_res.data:
            return pref_res.data[0]
    except Exception:
        logger.warning("user_preferences read failed", exc_info=True)
    return None


def _rows_to_match_results(
    rows: list[dict],
    preferences: dict | None,
) -> list[MatchResult]:
    rows = [
        with_skill_counts(r)
        for r in filter_rows_by_skill_gate(dedupe_match_rows_by_listing(rows))
        if not job_row_is_non_job(r.get("jobs"))
    ]
    matches: list[MatchResult] = []
    for raw in rows:
        m = dict(raw)
        job_data = m.pop("jobs", {}) if isinstance(m, dict) else {}
        if isinstance(job_data, dict) and "job_skills" in job_data:
            job_skill_names = skills_from_job_embed(job_data)
            job_data = {k: v for k, v in job_data.items() if k != "job_skills"}
            job_data["skills_required"] = job_skill_names
            job_data["skills"] = job_skill_names
        adjusted_score, adjusted_bonus, adjustment_note = apply_preferences_to_match(
            base_score=m["score"],
            base_bonus=float(m.get("bonus_score") or 0),
            job=job_data,
            preferences=preferences,
        )
        explanation = m.get("explanation") or ""
        if adjustment_note and adjustment_note not in explanation:
            explanation = (explanation + " " + adjustment_note).strip()
        matches.append(
            MatchResult.from_stored_row(
                job=Job(**job_data),
                row=m,
                adjusted_score=adjusted_score,
                adjusted_bonus=adjusted_bonus,
                explanation=explanation or None,
            )
        )
    matches.sort(key=lambda mr: mr.score, reverse=True)
    return matches


async def _build_match_list_response(
    user_id: str,
    supabase,
    *,
    stored_rows: list[dict],
    last_batch_run_at: str | None = None,
    from_cache: bool = False,
    limit: int = 50,
) -> MatchList:
    await backfill_match_credits(user_id, supabase)
    quota = await build_match_quota_snapshot(user_id, supabase)
    preferences = await _load_user_preferences(user_id, supabase)
    matches = _rows_to_match_results(list(stored_rows), preferences)
    parsed_batch_at = _parse_dt(last_batch_run_at)
    return MatchList(
        matches=matches[:limit],
        last_batch_run_at=parsed_batch_at,
        from_cache=from_cache,
        **quota,
    )


async def _primary_cv_id(user_id: str, supabase) -> str | None:
    cv_result = (
        supabase.table("cvs")
        .select("id")
        .eq("user_id", user_id)
        .eq("is_primary", True)
        .limit(1)
        .execute()
    )
    return cv_result.data[0]["id"] if cv_result.data else None


async def _match_and_credit_user(user_id: str, cv_id: str, supabase) -> int:
    matches = await run_matching_for_user(user_id, supabase)
    await store_matches(user_id, cv_id, matches, supabase)
    job_ids = [m["job_id"] for m in matches if m.get("job_id")]
    newly_credited_job_ids = await credit_matches_for_cycle(user_id, job_ids, supabase)
    if newly_credited_job_ids:
        try:
            await notify_high_match_web_pushes(
                user_id, newly_credited_job_ids, supabase
            )
        except Exception:
            logger.warning(
                "high-match web push dispatch failed for user=%s", user_id, exc_info=True
            )
    return len(newly_credited_job_ids)


def _auto_match_digest_allowed(user: dict) -> bool:
    """Mid-day auto-match digests honour alert_frequency."""
    freq = (user.get("alert_frequency") or "daily").strip().lower()
    if freq in ("muted", "weekly"):
        return False
    return True


async def _send_due_digest(user: dict, supabase, now: datetime) -> bool:
    if not _auto_match_digest_allowed(user):
        return False
    if not alerts_not_muted(user):
        return False
    if not _notification_due(user, now):
        return False
    lookback_start = _digest_lookback_start(user, now)
    rows = (
        supabase.table("matches")
        .select("job_id, score, matched_skills, credited_at, jobs(title, company, company_id, apply_url, source_url, companies(slug))")
        .eq("user_id", user["id"])
        # Exclude dismissed rows — a user who hid a match must not be
        # re-notified about it via WhatsApp/email digests.
        .in_("status", list(_MATCH_ACTIVE_STATUSES))
        .gte("credited_at", lookback_start.isoformat())
        .order("score", desc=True)
        .limit(10)
        .execute()
    )
    matches = dedupe_match_rows_by_listing(rows.data or [])
    if not matches:
        return False

    legacy = _channels(user)
    sent = False
    phone = (user.get("whatsapp_number") or user.get("phone") or "").strip()

    sent_ids = await _fetch_sent_job_ids(user["id"], supabase)

    if (
        wants_whatsapp_digest(user)
        and phone
        and legacy.get("whatsapp", True)
        and not user_in_quiet_hours(user, now)
    ):
        whatsapp_matches = [m for m in matches if str(m.get("job_id")) not in sent_ids]
        if whatsapp_matches:
            try:
                await send_match_digest(
                    phone,
                    [
                        {
                            "title": (m.get("jobs") or {}).get("title"),
                            "company": (m.get("jobs") or {}).get("company"),
                            "score": m.get("score", 0),
                            "matched_skills": m.get("matched_skills", []),
                        }
                        for m in whatsapp_matches[:3]
                    ],
                )
                await record_digest_notifications(
                    user["id"],
                    [str(m["job_id"]) for m in whatsapp_matches[:3] if m.get("job_id")],
                    "whatsapp_auto_match",
                    supabase,
                    now=now,
                )
                sent = True
            except Exception:
                logger.warning("auto-match WhatsApp digest failed for user=%s", user["id"], exc_info=True)

    if wants_email_digest(user) and legacy.get("email", True):
        email_matches = [m for m in matches if str(m.get("job_id")) not in sent_ids]
        if email_matches:
            try:
                if await send_match_digest_email(user["id"], email_matches[:5], supabase):
                    await record_digest_notifications(
                        user["id"],
                        [str(m["job_id"]) for m in email_matches[:5] if m.get("job_id")],
                        "email_auto_match",
                        supabase,
                        now=now,
                    )
                    sent = True
            except Exception:
                logger.warning("auto-match email digest failed for user=%s", user["id"], exc_info=True)

    if sent:
        supabase.table("users").update(
            {"last_notification_at": now.isoformat()}
        ).eq("id", user["id"]).execute()
    return sent


@router.get("", response_model=MatchList)
@offload_event_loop
async def get_matches(
    min_score: float = Query(_MATCH_API_DISPLAY_MIN_SCORE, ge=0, le=100),
    limit: int = Query(10, ge=1, le=50),
    include_closed: bool = Query(
        False,
        description="Deprecated alias for include_archived.",
    ),
    include_archived: bool = Query(
        False,
        description="When true, include matches for archived jobs.",
    ),
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    show_archived = include_archived or include_closed
    await backfill_match_credits(user_id, supabase)
    quota = await build_match_quota_snapshot(user_id, supabase)
    # Wider fetch for preference re-rank, capped by tier delivery quota.
    _, effective_limit, _ = await get_user_tier_limit(user_id, supabase)
    candidate_limit = max(limit * 3, 30)
    if effective_limit < 99999:
        candidate_limit = min(candidate_limit, effective_limit)
    delivered_rows = await fetch_delivered_match_rows(
        user_id,
        supabase,
        min_score=min_score,
        limit=candidate_limit,
        include_archived=show_archived,
    )

    preferences = await _load_user_preferences(user_id, supabase)
    matches = _rows_to_match_results(delivered_rows, preferences)
    if not show_archived:
        filtered: list[MatchResult] = []
        for m in matches:
            job_row = m.job.model_dump()
            if include_in_default_feed(job_row, include_archived=False):
                filtered.append(m)
        matches = filtered
    return MatchList(matches=matches[:limit], **quota)


class MatchTailorCvResponse(BaseModel):
    generation_id: str
    markdown: str
    word_count: int
    job_title: str
    company: Optional[str] = None
    cached: bool = False
    duration_ms: Optional[int] = None
    estimated_cost_usd: Optional[float] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    # PR V: surface which model produced the output so the frontend can
    # render a small "Generated with Gemini 2.5 Pro" badge for paid users.
    # Optional so legacy/cached rows that pre-date PR V still serialize.
    model: Optional[str] = None


def _resolve_owned_match_row(
    user_id: str,
    match_or_job_id: str,
    supabase,
) -> dict:
    """Resolve a matches row by primary key or job_id (live RPC feeds may expose job_id as id)."""
    for column in ("id", "job_id"):
        res = (
            supabase.table("matches")
            .select("id, status, job_id")
            .eq(column, match_or_job_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if res.data:
            return res.data[0]
    raise HTTPException(status_code=404, detail="Match not found")


@router.post("/{match_id}/dismiss", response_model=MatchDismissResponse)
def dismiss_match(
    match_id: str,
    body: MatchDismissRequest | None = None,
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    """Soft-hide a match from the user's feed (status dismissed)."""
    reason = body.reason if body else None
    note = (body.note or "").strip() if body and body.note else None
    if reason is not None and reason not in VALID_DISMISS_REASONS:
        raise HTTPException(status_code=422, detail="Invalid dismiss reason")
    if note and reason != "other":
        raise HTTPException(
            status_code=422,
            detail="Note is only accepted when reason is other",
        )

    row = _resolve_owned_match_row(user_id, match_id, supabase)
    resolved_match_id = str(row["id"])
    if row.get("status") == "dismissed":
        return MatchDismissResponse(
            match_id=resolved_match_id, status="dismissed", reason=reason
        )
    now_iso = datetime.now(timezone.utc).isoformat()
    patch: dict[str, str] = {
        "status": "dismissed",
        "dismissed_at": now_iso,
    }
    if reason:
        patch["dismiss_reason"] = reason
    if note:
        patch["dismiss_note"] = note
    updated = (
        supabase.table("matches")
        .update(patch)
        .eq("id", resolved_match_id)
        .eq("user_id", user_id)
        .execute()
    )
    if not updated.data:
        raise HTTPException(status_code=500, detail="Could not hide match")
    try:
        supabase.table("analytics_events").insert(
            {
                "event": "match_dismissed",
                "user_id": user_id,
                "properties": {
                    "match_id": resolved_match_id,
                    "job_id": row.get("job_id"),
                    "reason": reason,
                    "note": note,
                },
            }
        ).execute()
    except Exception:
        logger.debug("match_dismissed analytics insert failed", exc_info=True)
    return MatchDismissResponse(
        match_id=resolved_match_id, status="dismissed", reason=reason
    )


@router.post("/{match_id}/tailor-cv", response_model=MatchTailorCvResponse)
@limiter.limit("5/minute")
async def tailor_cv_for_match(
    request: Request,
    match_id: str,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Generate a markdown CV tailored to the matched job (Professional+).

    PR V: paid tiers (anything not 'free') are routed through
    settings.llm_model_premium (default Gemini 2.5 Pro). Free-trial
    superadmin overrides still get the baseline model unless their
    subscription_tier itself is paid.
    """
    user_id = current_user["id"]

    await verify_tier_access(
        FEATURE_MATCH_TAILORED_CV,
        user_id,
        supabase,
        is_superadmin=is_superadmin(current_user),
    )

    # PR V: get_current_user only selects id/phone/role — fetch the
    # subscription_tier inline. One extra SELECT per tailor request;
    # the endpoint is rate-limited at 5/minute so the cost is bounded.
    tier_res = (
        supabase.table("users")
        .select("subscription_tier")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    user_tier = (
        tier_res.data[0].get("subscription_tier") if tier_res.data else None
    )
    is_premium = _is_paid_tier_for_premium_llm(user_tier)

    match_res = (
        supabase.table("matches")
        .select(
            "id, user_id, job_id, matched_skills, missing_skills, "
            "jobs(title, company, description, job_skills(skills(name)))"
        )
        .eq("id", match_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not match_res.data:
        raise HTTPException(status_code=404, detail="Match not found")
    match_row = match_res.data[0]
    job = match_row.get("jobs") or {}
    if not job:
        raise HTTPException(status_code=404, detail="Job not found for this match")

    existing = (
        supabase.table("cv_generations")
        .select("id, content, word_count, job_title, company")
        .eq("user_id", user_id)
        .eq("match_id", match_id)
        .eq("source", "match_tailored")
        .limit(1)
        .execute()
    )
    if existing.data:
        row = existing.data[0]
        return MatchTailorCvResponse(
            generation_id=str(row["id"]),
            markdown=row.get("content") or "",
            word_count=int(row.get("word_count") or 0),
            job_title=row.get("job_title") or job.get("title") or "",
            company=row.get("company") or job.get("company"),
            cached=True,
        )

    cv_res = (
        supabase.table("cvs")
        .select("id, raw_text")
        .eq("user_id", user_id)
        .eq("is_primary", True)
        .limit(1)
        .execute()
    )
    if not cv_res.data or not cv_res.data[0].get("raw_text"):
        raise HTTPException(
            status_code=422,
            detail="Upload a CV first. We need your CV to tailor it for this role.",
        )
    cv = cv_res.data[0]

    job_title = job.get("title") or "Role"
    company = job.get("company")
    job_skills = skills_from_job_embed(job)

    try:
        result = await generate_tailored_cv_for_match(
            master_cv_markdown=cv["raw_text"],
            job_title=job_title,
            company=company,
            job_description=job.get("description"),
            skills_required=[str(s) for s in job_skills],
            overlapping_skills=[str(s) for s in (match_row.get("matched_skills") or [])],
            missing_skills=[str(s) for s in (match_row.get("missing_skills") or [])],
            is_premium_tier=is_premium,
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if result.get("degraded"):
        raise HTTPException(status_code=503, detail=result.get("content") or "AI temporarily unavailable")

    insert_res = supabase.table("cv_generations").insert({
        "user_id": user_id,
        "cv_id": cv["id"],
        "match_id": match_id,
        "source": "match_tailored",
        "job_title": job_title,
        "company": company,
        "content": result["content"],
        "word_count": result["word_count"],
        "metadata": {
            "match_id": match_id,
            "format": "markdown",
            "model": result.get("model"),
            "is_premium_tier": is_premium,
        },
    }).execute()
    if not insert_res.data:
        raise HTTPException(status_code=500, detail="Failed to store tailored CV")

    gen_id = str(insert_res.data[0]["id"])
    return MatchTailorCvResponse(
        generation_id=gen_id,
        markdown=result["content"],
        word_count=result["word_count"],
        job_title=job_title,
        company=company,
        cached=False,
        duration_ms=result.get("duration_ms"),
        estimated_cost_usd=result.get("estimated_cost_usd"),
        prompt_tokens=result.get("prompt_tokens"),
        completion_tokens=result.get("completion_tokens"),
        model=result.get("model"),
    )


@router.get("/{user_id}", response_model=MatchList, deprecated=True)
@offload_event_loop
async def get_matches_for_user(
    user_id: str,
    response: Response,
    min_score: float = Query(_MATCH_API_DISPLAY_MIN_SCORE, ge=0, le=100),
    limit: int = Query(10, ge=1, le=50),
    current_user_id: str = Depends(get_current_user_id),
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Live hybrid scores from match_jobs_for_user RPC (deprecated — prefer GET /matches).

    Quota enforcement uses credited_at + Lusaka month (see docs/MATCH_QUOTA.md).
    """
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/v1/matches>; rel="successor-version"'
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="Cannot view another user's matches")

    await assert_match_delivery_quota(
        user_id,
        supabase,
        is_superadmin=is_superadmin(current_user),
    )

    quota = await build_match_quota_snapshot(user_id, supabase)

    try:
        rpc_rows = await run_matching_for_user(
            user_id, supabase, limit=limit, min_score=min_score
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        logger.exception("match_jobs_for_user RPC failed for user=%s", user_id)
        raise HTTPException(
            status_code=503,
            detail="Matching is temporarily unavailable. Try again shortly.",
        )

    job_ids = [str(row["job_id"]) for row in rpc_rows if row.get("job_id")]
    jobs_by_id = await fetch_jobs_by_ids(job_ids, supabase)

    stored_by_job: dict[str, dict] = {}
    if job_ids:
        stored_res = (
            supabase.table("matches")
            .select("id, job_id, created_at, explanation")
            .eq("user_id", user_id)
            .in_("job_id", job_ids)
            .execute()
        )
        stored_by_job = {
            str(row["job_id"]): row
            for row in (stored_res.data or [])
            if isinstance(row, dict) and row.get("job_id")
        }

    preferences = None
    try:
        pref_res = (
            supabase.table("user_preferences")
            .select(
                "target_roles, salary_min, salary_max, salary_frequency, "
                "preferred_work_arrangement, acceptable_regions"
            )
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if pref_res.data:
            preferences = pref_res.data[0]
    except Exception:
        logger.warning(
            "user_preferences read failed in /matches/{user_id}", exc_info=True
        )

    matches: list[MatchResult] = []
    for row in rpc_rows:
        job_id = str(row.get("job_id") or "")
        job_data = jobs_by_id.get(job_id)
        if not job_data:
            continue
        stored = stored_by_job.get(job_id, {})
        adjusted_score, adjusted_bonus, adjustment_note = apply_preferences_to_match(
            base_score=float(row.get("final_score") or row.get("score") or 0),
            base_bonus=float(row.get("bonus_score") or 0),
            job=job_data,
            preferences=preferences,
        )
        explanation = stored.get("explanation") or row.get("explanation") or ""
        if adjustment_note and adjustment_note not in explanation:
            explanation = (explanation + " " + adjustment_note).strip()
        matches.append(
            MatchResult.from_rpc_row(
                job=Job(**job_data),
                row=row,
                match_id=stored.get("id") or job_id,
                created_at=stored.get("created_at")
                or datetime.now(timezone.utc),
                explanation=explanation or None,
                adjusted_score=adjusted_score,
                adjusted_bonus=adjusted_bonus,
            )
        )

    matches.sort(key=lambda mr: mr.score, reverse=True)
    delivered = matches[:limit]
    return MatchList(matches=delivered, **quota)


@router.post("/refresh", response_model=MatchRefreshResponse)
@limiter.limit("5/minute")
async def refresh_matches(
    request: Request,
    min_score: float = Query(_MATCH_API_DISPLAY_MIN_SCORE, ge=0, le=100),
    limit: int = Query(50, ge=1, le=50),
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    """Return cached nightly batch matches; live RPC when none (or none visible) exist."""
    batch_id, batch_at = await get_latest_batch_for_user(user_id, supabase)
    if batch_id:
        rows = await fetch_cached_batch_matches(
            user_id,
            supabase,
            batch_run_id=batch_id,
            min_score=min_score,
            limit=limit,
        )
        # Only short-circuit on the cached batch when it actually has
        # something to show. An existing-but-empty batch (nightly run
        # produced nothing, or every row scored under min_score) previously
        # made this endpoint a no-op: it reported success while the user
        # stayed at zero matches forever. Fall through to the on-demand
        # recompute instead so "Refresh matches" always recomputes when the
        # user sees an empty queue.
        if rows:
            body = await _build_match_list_response(
                user_id,
                supabase,
                stored_rows=rows,
                last_batch_run_at=batch_at,
                from_cache=True,
                limit=limit,
            )
            return MatchRefreshResponse(
                **body.model_dump(),
                message=None,
                refresh_computing=False,
            )

    cv_id = await _primary_cv_id(user_id, supabase)
    if not cv_id:
        raise HTTPException(status_code=422, detail="Upload a CV first before matching")

    try:
        await run_on_demand_match_for_user(user_id, cv_id, supabase, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        logger.exception("on-demand match fallback failed for user=%s", user_id)
        raise HTTPException(
            status_code=503,
            detail="Matching is temporarily unavailable. Try again shortly.",
        )

    batch_id, batch_at = await get_latest_batch_for_user(user_id, supabase)
    rows = await fetch_cached_batch_matches(
        user_id,
        supabase,
        batch_run_id=batch_id or "",
        min_score=min_score,
        limit=limit,
    )
    body = await _build_match_list_response(
        user_id,
        supabase,
        stored_rows=rows,
        last_batch_run_at=batch_at,
        from_cache=False,
        limit=limit,
    )
    return MatchRefreshResponse(
        **body.model_dump(),
        message="Your matches are computing — check back in a moment.",
        refresh_computing=True,
    )


@router.post("/trigger")
@limiter.limit("3/minute")
async def trigger_matching(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    user_id = current_user["id"]

    if not is_superadmin(current_user):
        await check_match_quota(user_id, supabase)

    cv_id = await _primary_cv_id(user_id, supabase)
    if not cv_id:
        raise HTTPException(status_code=422, detail="Upload a CV first before matching")

    background_tasks.add_task(_run_matching_task, user_id, cv_id, supabase)
    return {"message": "Matching started. Results will be available shortly.", "estimated_seconds": 15}


async def _run_matching_task(user_id: str, cv_id: str, supabase):
    # Background task: must not propagate exceptions (would crash the
    # worker silently). But we MUST log them — a silent except-pass here
    # is what hid the match_jobs_for_user 42804 type-mismatch in prod for
    # weeks (slice 2D-1f).
    try:
        new_credited = await _match_and_credit_user(user_id, cv_id, supabase)
        if new_credited:
            digest_rows = (
                supabase.table("matches")
                .select(
                    "job_id, score, matched_skills, jobs(title, company, company_id, apply_url, source_url, companies(slug))"
                )
                .eq("user_id", user_id)
                # Never re-surface dismissed matches in digests.
                .in_("status", list(_MATCH_ACTIVE_STATUSES))
                .not_.is_("credited_at", "null")
                .order("score", desc=True)
                .limit(5)
                .execute()
            )
            digest_rows_data = dedupe_match_rows_by_listing(digest_rows.data or [])
            sent_ids = await _fetch_sent_job_ids(user_id, supabase)
            matches_to_send = [
                m for m in digest_rows_data if str(m.get("job_id")) not in sent_ids
            ]

            user_res = (
                supabase.table("users")
                .select(
                    "phone, whatsapp_number, whatsapp_verified, email_notifications_enabled, "
                    "preferred_notification_channel, quiet_hours_start, quiet_hours_end, "
                    "display_timezone, subscription_tier"
                )
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            user = (user_res.data or [{}])[0] if user_res.data else {}
            now = datetime.now(timezone.utc)
            phone = (user.get("whatsapp_number") or user.get("phone") or "").strip()

            if (
                matches_to_send
                and wants_whatsapp_digest(user)
                and phone
                and not user_in_quiet_hours(user, now)
            ):
                try:
                    await send_match_digest(
                        phone,
                        [
                            {
                                "title": (m.get("jobs") or {}).get("title"),
                                "company": (m.get("jobs") or {}).get("company"),
                                "score": m.get("score", 0),
                                "matched_skills": m.get("matched_skills", []),
                            }
                            for m in matches_to_send[:3]
                        ],
                    )
                    await record_digest_notifications(
                        user_id,
                        [
                            str(m["job_id"])
                            for m in matches_to_send[:3]
                            if m.get("job_id")
                        ],
                        "whatsapp_auto_match",
                        supabase,
                        now=now,
                    )
                except Exception:
                    logger.warning(
                        "match digest WhatsApp failed for user=%s", user_id, exc_info=True
                    )

            if matches_to_send and wants_email_digest(user):
                try:
                    if await send_match_digest_email(user_id, matches_to_send, supabase):
                        await record_digest_notifications(
                            user_id,
                            [str(m["job_id"]) for m in matches_to_send if m.get("job_id")],
                            "email_auto_match",
                            supabase,
                        )
                except Exception:
                    logger.warning(
                        "match digest email failed for user=%s", user_id, exc_info=True
                    )
    except Exception:
        logger.error(
            "matching task failed for user=%s cv=%s", user_id, cv_id, exc_info=True
        )


@router.post("/cron-tick", response_model=CronTickResponse)
async def cron_tick(
    limit: int = Query(100, ge=1, le=500),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_ingest_header(settings, ingest_api_key, x_ingest_api_key)
    now = datetime.now(timezone.utc)
    users_res = (
        supabase.table("users")
        .select(
            "id, subscription_tier, last_auto_match_at, auto_match_enabled, "
            "notification_channels, last_notification_at, phone, email, "
            "whatsapp_number, whatsapp_verified, email_notifications_enabled, "
            "preferred_notification_channel, quiet_hours_start, quiet_hours_end, "
            "display_timezone, alert_frequency"
        )
        .eq("auto_match_enabled", True)
        .neq("subscription_tier", "free")
        .neq("alert_frequency", "muted")
        .limit(limit)
        .execute()
    )

    users_processed = 0
    new_matches_total = 0
    for user in users_res.data or []:
        if not _row_needs_auto_match(user, now):
            continue
        cv_id = await _primary_cv_id(user["id"], supabase)
        if not cv_id:
            continue
        new_credited = await _match_and_credit_user(user["id"], cv_id, supabase)
        users_processed += 1
        new_matches_total += new_credited
        supabase.table("users").update(
            {"last_auto_match_at": now.isoformat()}
        ).eq("id", user["id"]).execute()
        if new_credited:
            await _send_due_digest(user, supabase, now)

    return CronTickResponse(
        users_processed=users_processed,
        new_matches_total=new_matches_total,
    )


@router.post("/send-notifications", response_model=NotificationDigestResponse)
async def send_notifications(
    limit: int = Query(100, ge=1, le=500),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_ingest_header(settings, ingest_api_key, x_ingest_api_key)
    now = datetime.now(timezone.utc)
    users_res = (
        supabase.table("users")
        .select(
            "id, phone, email, subscription_tier, auto_match_enabled, "
            "notification_channels, last_notification_at, whatsapp_number, "
            "whatsapp_verified, email_notifications_enabled, preferred_notification_channel, "
            "quiet_hours_start, quiet_hours_end, display_timezone, alert_frequency"
        )
        .eq("auto_match_enabled", True)
        .neq("alert_frequency", "muted")
        .limit(limit)
        .execute()
    )
    users_processed = 0
    notifications_sent = 0
    for user in users_res.data or []:
        if not _notification_due(user, now):
            continue
        users_processed += 1
        if await _send_due_digest(user, supabase, now):
            notifications_sent += 1
    return NotificationDigestResponse(
        users_processed=users_processed,
        notifications_sent=notifications_sent,
    )
