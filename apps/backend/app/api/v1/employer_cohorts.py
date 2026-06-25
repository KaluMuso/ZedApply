"""Employer integration: cohort requests and talent shortlists."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.deps import get_current_user_id, get_supabase
from app.schemas.institutions import EmployerCohortRequestBody, EmployerShortlistBody
from app.core.employer_tier_gating import load_employer_membership

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employers/cohorts", tags=["Employer Cohorts"])

_POST_ROLES = frozenset({"owner", "admin", "recruiter"})
_APPROVED_REQUEST_STATUSES = ("accepted", "fulfilled")


def _approved_institution_ids(employer_id: str, supabase: Client) -> set[str]:
    """Institution IDs where this employer has an accepted cohort relationship."""
    res = (
        supabase.table("employer_cohort_requests")
        .select("institution_id")
        .eq("employer_id", employer_id)
        .in_("status", list(_APPROVED_REQUEST_STATUSES))
        .execute()
    )
    return {
        str(row["institution_id"])
        for row in (res.data or [])
        if row.get("institution_id")
    }


def _member_institution_id(cohort_member_id: str, supabase: Client) -> str | None:
    """Resolve training_institution id for a cohort member."""
    res = (
        supabase.table("cohort_members")
        .select("cohort_id, institution_cohorts(institution_id)")
        .eq("id", cohort_member_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        return None
    cohort = res.data[0].get("institution_cohorts") or {}
    inst_id = cohort.get("institution_id")
    return str(inst_id) if inst_id else None


def _require_approved_institution_access(
    employer_id: str,
    institution_id: str,
    supabase: Client,
) -> None:
    if institution_id not in _approved_institution_ids(employer_id, supabase):
        raise HTTPException(
            status_code=403,
            detail="No approved cohort request for this institution",
        )


@router.post("/requests", status_code=status.HTTP_201_CREATED)
async def request_cohort(
    body: EmployerCohortRequestBody,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    """Employer requests a cohort of students for apprenticeship/placement."""
    employer_id, _, seat = await load_employer_membership(user_id, supabase)
    if seat.get("role") not in _POST_ROLES:
        raise HTTPException(status_code=403, detail="Your role cannot request cohorts")

    res = supabase.table("employer_cohort_requests").insert({
        "employer_id": employer_id,
        "institution_id": body.institution_id,
        "program_trade": body.program_trade,
        "headcount": body.headcount,
        "placement_type": body.placement_type,
        "message": body.message,
    }).execute()
    row = res.data[0] if res.data else {}
    return {"id": row.get("id"), "status": "pending"}


@router.get("/requests")
async def list_cohort_requests(
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    employer_id, _, _ = await load_employer_membership(user_id, supabase)
    res = (
        supabase.table("employer_cohort_requests")
        .select("*")
        .eq("employer_id", employer_id)
        .order("created_at", desc=True)
        .limit(50)
        .execute()
    )
    return {"items": res.data or []}


@router.post("/shortlist", status_code=status.HTTP_201_CREATED)
async def shortlist_student(
    body: EmployerShortlistBody,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    """Add a cohort student to employer talent shortlist."""
    employer_id, _, seat = await load_employer_membership(user_id, supabase)
    if seat.get("role") not in _POST_ROLES:
        raise HTTPException(status_code=403, detail="Your role cannot shortlist candidates")

    institution_id = _member_institution_id(body.cohort_member_id, supabase)
    if not institution_id:
        raise HTTPException(status_code=404, detail="Cohort member not found")
    _require_approved_institution_access(employer_id, institution_id, supabase)

    supabase.table("employer_talent_shortlists").upsert({
        "employer_id": employer_id,
        "cohort_member_id": body.cohort_member_id,
        "note": body.note,
        "created_by_user_id": user_id,
    }, on_conflict="employer_id,cohort_member_id").execute()
    return {"ok": True}


@router.get("/shortlist")
async def list_shortlist(
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    employer_id, _, _ = await load_employer_membership(user_id, supabase)
    res = (
        supabase.table("employer_talent_shortlists")
        .select(
            "*, cohort_members(full_name, trade, program, placement_status)"
        )
        .eq("employer_id", employer_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )
    return {"items": res.data or []}


@router.get("/talent-pools")
async def browse_talent_pools(
    trade: str | None = None,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    """Browse anonymised cohort talent pools by trade (consent-gated contact elsewhere)."""
    employer_id, _, _ = await load_employer_membership(user_id, supabase)
    approved_institutions = _approved_institution_ids(employer_id, supabase)
    if not approved_institutions:
        return {"items": [], "total": 0}

    cohort_res = (
        supabase.table("institution_cohorts")
        .select("id")
        .in_("institution_id", list(approved_institutions))
        .execute()
    )
    cohort_ids = [row["id"] for row in (cohort_res.data or []) if row.get("id")]
    if not cohort_ids:
        return {"items": [], "total": 0}

    query = (
        supabase.table("cohort_members")
        .select("id, trade, program, placement_status, year_of_study, skills")
        .in_("cohort_id", cohort_ids)
        .in_("placement_status", ["pending", "matched"])
        .limit(100)
    )
    if trade:
        pattern = f"%{trade.replace('%', '').strip()}%"
        query = query.ilike("trade", pattern)

    res = query.execute()
    return {"items": res.data or [], "total": len(res.data or [])}
