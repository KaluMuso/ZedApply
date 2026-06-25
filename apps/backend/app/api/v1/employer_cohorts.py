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

    member_check = (
        supabase.table("cohort_members")
        .select("id")
        .eq("id", body.cohort_member_id)
        .limit(1)
        .execute()
    )
    if not member_check.data:
        raise HTTPException(status_code=404, detail="Cohort member not found")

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
        .select("*, cohort_members(full_name, trade, program, phone, placement_status)")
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
    del employer_id

    query = (
        supabase.table("cohort_members")
        .select("id, trade, program, placement_status, year_of_study, skills")
        .in_("placement_status", ["pending", "matched"])
        .limit(100)
    )
    if trade:
        pattern = f"%{trade.replace('%', '').strip()}%"
        query = query.ilike("trade", pattern)

    res = query.execute()
    return {"items": res.data or [], "total": len(res.data or [])}
