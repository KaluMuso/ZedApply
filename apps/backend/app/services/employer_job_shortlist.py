"""Matched-candidate shortlist for employer job postings."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException
from supabase import Client

from app.schemas.employer import (
    EMPLOYER_SHORTLIST_MIN_MATCH_SCORE,
    JobShortlistCandidate,
    JobShortlistResponse,
    UnlockShortlistCandidateResponse,
)
from app.services.employer_jobs import load_employer_job
from app.services.employer_search import _headline_from_parsed
from app.services.employer_shortlist_credits import (
    debit_shortlist_credit,
    get_shortlist_wallet,
)

logger = logging.getLogger(__name__)


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def _first_rows(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _skill_names_from_parsed(
    parsed: dict[str, Any] | None,
    match_row: dict[str, Any],
) -> list[str]:
    names: list[str] = []
    if parsed and isinstance(parsed.get("skills"), list):
        for s in parsed["skills"][:12]:
            if isinstance(s, str):
                names.append(s)
            elif isinstance(s, dict) and s.get("name"):
                names.append(str(s["name"]))
    matched = match_row.get("matched_skills") or []
    if isinstance(matched, list):
        for s in matched:
            if isinstance(s, str):
                names.append(s)
    return list(dict.fromkeys(names))[:12]


def _load_unlocked_ids(
    supabase: Client, *, employer_id: str, job_id: str
) -> set[str]:
    res = (
        supabase.table("employer_shortlist_unlocks")
        .select("candidate_user_id")
        .eq("employer_id", employer_id)
        .eq("job_id", job_id)
        .execute()
    )
    return {str(r["candidate_user_id"]) for r in _first_rows(res.data)}


def _require_published_job(
    supabase: Client, *, employer_id: str, job_id: str
) -> dict[str, Any]:
    job = load_employer_job(
        supabase,
        employer_id=employer_id,
        job_id=job_id,
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job listing not found")
    if not job.get("listing_paid_at"):
        raise HTTPException(
            status_code=402,
            detail="Publish this job listing before viewing matched candidates.",
        )
    return {**job, "title": job.get("title") or "Job"}


def _build_candidate_preview(
    *,
    match_row: dict[str, Any],
    user_row: dict[str, Any],
    parsed: dict[str, Any] | None,
    unlocked: bool,
) -> JobShortlistCandidate:
    matched = match_row.get("matched_skills") or []
    if isinstance(matched, str):
        matched = [matched]
    matched = [str(s) for s in matched][:8]
    missing = match_row.get("missing_skills") or []
    if isinstance(missing, str):
        missing = [missing]
    missing = [str(s) for s in missing][:8]

    hint = f"Matched: {', '.join(matched[:4])}" if matched else None

    base = JobShortlistCandidate(
        candidate_id=str(user_row["id"]),
        match_id=str(match_row.get("id")) if match_row.get("id") else None,
        match_score=float(match_row.get("score") or 0),
        unlocked=unlocked,
        headline=_headline_from_parsed(parsed),
        location=user_row.get("location"),
        years_experience=user_row.get("years_experience"),
        skills=_skill_names_from_parsed(parsed, match_row),
        matched_skills=matched,
        missing_skills=missing,
        match_hint=hint,
    )
    if unlocked:
        return base.model_copy(
            update={
                "full_name": user_row.get("full_name"),
                "phone": user_row.get("phone"),
                "email": user_row.get("email"),
            }
        )
    return base


async def list_job_shortlist(
    supabase: Client,
    *,
    employer_id: str,
    job_id: str,
) -> JobShortlistResponse:
    job = _require_published_job(supabase, employer_id=employer_id, job_id=job_id)
    unlocked_ids = _load_unlocked_ids(supabase, employer_id=employer_id, job_id=job_id)
    wallet = get_shortlist_wallet(supabase, employer_id)

    matches_res = (
        supabase.table("matches")
        .select("id, user_id, score, matched_skills, missing_skills")
        .eq("job_id", job_id)
        .gte("score", EMPLOYER_SHORTLIST_MIN_MATCH_SCORE)
        .order("score", desc=True)
        .limit(50)
        .execute()
    )
    candidates: list[JobShortlistCandidate] = []

    for match_row in _first_rows(matches_res.data):
        uid = str(match_row["user_id"])
        user_res = (
            supabase.table("users")
            .select(
                "id, location, years_experience, full_name, phone, email, "
                "profile_visible_to_employers, is_active"
            )
            .eq("id", uid)
            .limit(1)
            .execute()
        )
        user_row = _first_row(user_res.data)
        if not user_row or not user_row.get("is_active", True):
            continue
        if not user_row.get("profile_visible_to_employers", True):
            continue

        cv_res = (
            supabase.table("cvs")
            .select("parsed_data")
            .eq("user_id", uid)
            .eq("is_primary", True)
            .limit(1)
            .execute()
        )
        cv_row = _first_row(cv_res.data)
        parsed = (
            cv_row.get("parsed_data")
            if cv_row and isinstance(cv_row.get("parsed_data"), dict)
            else {}
        )

        candidates.append(
            _build_candidate_preview(
                match_row=match_row,
                user_row=user_row,
                parsed=parsed,
                unlocked=uid in unlocked_ids,
            )
        )

    return JobShortlistResponse(
        job_id=job_id,
        job_title=str(job.get("title") or "Job"),
        candidates=candidates,
        total=len(candidates),
        unlocked_count=len(unlocked_ids),
        credits_balance=int(wallet.get("credits_balance") or 0),
    )


async def unlock_job_shortlist_candidate(
    supabase: Client,
    *,
    employer_id: str,
    job_id: str,
    candidate_user_id: str,
    unlocked_by_user_id: str,
) -> UnlockShortlistCandidateResponse:
    _require_published_job(supabase, employer_id=employer_id, job_id=job_id)

    existing = (
        supabase.table("employer_shortlist_unlocks")
        .select("id")
        .eq("employer_id", employer_id)
        .eq("job_id", job_id)
        .eq("candidate_user_id", candidate_user_id)
        .limit(1)
        .execute()
    )
    already = _first_row(existing.data)

    match_res = (
        supabase.table("matches")
        .select("id, user_id, score, matched_skills, missing_skills")
        .eq("job_id", job_id)
        .eq("user_id", candidate_user_id)
        .gte("score", EMPLOYER_SHORTLIST_MIN_MATCH_SCORE)
        .limit(1)
        .execute()
    )
    match_row = _first_row(match_res.data)
    if not match_row:
        raise HTTPException(
            status_code=404,
            detail="No qualified match found for this candidate on this job",
        )

    user_res = (
        supabase.table("users")
        .select(
            "id, location, years_experience, full_name, phone, email, "
            "profile_visible_to_employers, is_active"
        )
        .eq("id", candidate_user_id)
        .limit(1)
        .execute()
    )
    user_row = _first_row(user_res.data)
    if not user_row or not user_row.get("profile_visible_to_employers", True):
        raise HTTPException(status_code=404, detail="Candidate not available")

    cv_res = (
        supabase.table("cvs")
        .select("id, parsed_data")
        .eq("user_id", candidate_user_id)
        .eq("is_primary", True)
        .limit(1)
        .execute()
    )
    cv_row = _first_row(cv_res.data)
    parsed = (
        cv_row.get("parsed_data")
        if cv_row and isinstance(cv_row.get("parsed_data"), dict)
        else {}
    )

    if not already:
        balance = int(get_shortlist_wallet(supabase, employer_id).get("credits_balance") or 0)
        if balance < 1:
            raise HTTPException(
                status_code=402,
                detail=(
                    "No shortlist credits remaining. "
                    "Purchase a K2,500 pack (20 unlocks) to view candidate details."
                ),
            )
        new_balance = debit_shortlist_credit(supabase, employer_id=employer_id)
        supabase.table("employer_shortlist_unlocks").insert(
            {
                "employer_id": employer_id,
                "job_id": job_id,
                "candidate_user_id": candidate_user_id,
                "match_id": match_row.get("id"),
                "unlocked_by_user_id": unlocked_by_user_id,
                "match_score": match_row.get("score"),
            }
        ).execute()
        if cv_row and cv_row.get("id"):
            supabase.table("cv_access_audit").insert(
                {
                    "employer_user_id": unlocked_by_user_id,
                    "candidate_user_id": candidate_user_id,
                    "cv_id": cv_row["id"],
                }
            ).execute()
        message = "Candidate unlocked — contact details revealed."
    else:
        new_balance = int(get_shortlist_wallet(supabase, employer_id).get("credits_balance") or 0)
        message = "Candidate already unlocked."

    candidate = _build_candidate_preview(
        match_row=match_row,
        user_row=user_row,
        parsed=parsed,
        unlocked=True,
    )
    return UnlockShortlistCandidateResponse(
        candidate=candidate,
        credits_balance=new_balance,
        message=message,
    )
