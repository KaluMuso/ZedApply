"""Admin CRUD for training institutions and admin assignment."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.deps import get_supabase, require_admin
from app.schemas.institutions import (
    InstitutionCreateBody,
    InstitutionAdminRole,
    TrainingInstitutionRow,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/institutions", tags=["Admin Institutions"])


@router.post("", response_model=TrainingInstitutionRow, status_code=status.HTTP_201_CREATED)
async def create_institution(
    body: InstitutionCreateBody,
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
):
    existing = (
        supabase.table("training_institutions")
        .select("id")
        .eq("slug", body.slug)
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=409, detail="Slug already exists")

    res = supabase.table("training_institutions").insert({
        "name": body.name,
        "slug": body.slug,
        "institution_type": body.institution_type.value,
        "province": body.province,
        "district": body.district,
        "address": body.address,
        "contact_email": body.contact_email,
        "contact_phone": body.contact_phone,
        "website": body.website,
        "programs": body.programs,
    }).execute()
    if not res.data:
        raise HTTPException(status_code=500, detail="Could not create institution")
    return TrainingInstitutionRow.model_validate(res.data[0])


@router.post("/{institution_id}/admins/{target_user_id}")
async def assign_institution_admin(
    institution_id: str,
    target_user_id: str,
    role: InstitutionAdminRole = InstitutionAdminRole.COORDINATOR,
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
):
    """Grant institution admin access to a user."""
    now = datetime.now(timezone.utc).isoformat()
    supabase.table("institution_admins").upsert({
        "institution_id": institution_id,
        "user_id": target_user_id,
        "role": role.value,
        "accepted_at": now,
    }, on_conflict="institution_id,user_id").execute()
    return {"ok": True, "institution_id": institution_id, "user_id": target_user_id}


@router.post("/{institution_id}/verify")
async def verify_institution(
    institution_id: str,
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
):
    supabase.table("training_institutions").update({
        "is_verified": True,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", institution_id).execute()
    return {"ok": True, "institution_id": institution_id, "is_verified": True}
