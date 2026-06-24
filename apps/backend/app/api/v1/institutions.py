"""Training institution portal — cohort analytics and member visibility."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.deps import get_current_user_id, get_supabase
from app.core.institution_auth import load_institution_membership
from app.schemas.institutions import (
    CohortAnalytics,
    CohortPublic,
    InstitutionMeResponse,
    InstitutionMemberPublic,
    InstitutionPublic,
)
from app.services.institution_analytics import compute_cohort_analytics

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/institutions", tags=["Institutions"])


def _institution(row: dict) -> InstitutionPublic:
    return InstitutionPublic.model_validate(row)


def _cohort(row: dict) -> CohortPublic:
    return CohortPublic.model_validate(row)


@router.get("/me", response_model=InstitutionMeResponse)
async def institution_me(
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    institution_id, institution, member = await load_institution_membership(
        user_id, supabase, require_staff=True
    )
    cohorts_res = (
        supabase.table("cohorts")
        .select("*")
        .eq("institution_id", institution_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )
    return InstitutionMeResponse(
        institution=_institution(institution),
        my_role=member["role"],
        cohorts=[_cohort(r) for r in (cohorts_res.data or [])],
    )


@router.get("/cohorts/{cohort_id}/analytics", response_model=CohortAnalytics)
async def cohort_analytics(
    cohort_id: str,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    institution_id, _, _ = await load_institution_membership(
        user_id, supabase, require_staff=True
    )
    try:
        return await compute_cohort_analytics(cohort_id, institution_id, supabase)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/cohorts/{cohort_id}/members", response_model=list[InstitutionMemberPublic])
async def cohort_members(
    cohort_id: str,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    institution_id, _, _ = await load_institution_membership(
        user_id, supabase, require_staff=True
    )
    cohort = (
        supabase.table("cohorts")
        .select("id")
        .eq("id", cohort_id)
        .eq("institution_id", institution_id)
        .limit(1)
        .execute()
    )
    if not cohort.data:
        raise HTTPException(status_code=404, detail="Cohort not found.")

    members_res = (
        supabase.table("institution_members")
        .select("id, user_id, institution_id, cohort_id, role, status, joined_at")
        .eq("cohort_id", cohort_id)
        .eq("role", "student")
        .order("joined_at", desc=True)
        .limit(1000)
        .execute()
    )
    members = members_res.data or []
    if not members:
        return []

    user_ids = [m["user_id"] for m in members]
    users_res = (
        supabase.table("users")
        .select("id, full_name, phone")
        .in_("id", user_ids)
        .execute()
    )
    users_by_id = {u["id"]: u for u in (users_res.data or [])}

    out: list[InstitutionMemberPublic] = []
    for m in members:
        u = users_by_id.get(m["user_id"], {})
        out.append(
            InstitutionMemberPublic(
                id=m["id"],
                user_id=m["user_id"],
                institution_id=m["institution_id"],
                cohort_id=m.get("cohort_id"),
                role=m["role"],
                status=m["status"],
                joined_at=m.get("joined_at"),
                full_name=u.get("full_name"),
                phone=u.get("phone"),
            )
        )
    return out
