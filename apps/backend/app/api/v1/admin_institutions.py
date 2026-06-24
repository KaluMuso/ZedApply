"""Admin endpoints for institutions, cohorts, and bulk student imports."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool
from supabase import Client

from app.core.deps import get_supabase, require_admin
from app.schemas.institutions import (
    AssignCounselorBody,
    BatchMatchCohortResponse,
    CohortCreate,
    CohortImportResponse,
    CohortPublic,
    InstitutionCreate,
    InstitutionListResponse,
    InstitutionPublic,
    InstitutionUpdate,
)
from app.services.companies_csv import slugify
from app.services.institution_csv import iter_cohort_csv_rows
from app.services.institution_invites import create_invite_row
from app.services.batch_matching import run_cohort_batch_match

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/institutions", tags=["Admin Institutions"])

_MAX_CSV_BYTES = 5 * 1024 * 1024


def _row_to_institution(row: dict) -> InstitutionPublic:
    return InstitutionPublic.model_validate(row)


def _row_to_cohort(row: dict) -> CohortPublic:
    return CohortPublic.model_validate(row)


async def _read_csv(file: UploadFile) -> bytes:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty CSV upload.")
    if len(raw) > _MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds 5 MB.")
    return raw


@router.get("", response_model=InstitutionListResponse)
async def list_institutions(
    supabase: Client = Depends(get_supabase),
    _admin=Depends(require_admin),
):
    res = (
        supabase.table("institutions")
        .select("*")
        .order("name")
        .limit(500)
        .execute()
    )
    items = [_row_to_institution(r) for r in (res.data or [])]
    return InstitutionListResponse(items=items, total=len(items))


@router.post("", response_model=InstitutionPublic, status_code=status.HTTP_201_CREATED)
async def create_institution(
    body: InstitutionCreate,
    supabase: Client = Depends(get_supabase),
    admin=Depends(require_admin),
):
    slug = slugify(body.name)
    if not slug:
        raise HTTPException(status_code=400, detail="Institution name required.")
    payload = body.model_dump(exclude_none=True)
    if payload.get("contact_email"):
        payload["contact_email"] = str(payload["contact_email"])
    payload["slug"] = slug
    try:
        ins = supabase.table("institutions").insert(payload).execute()
    except Exception as exc:
        if "duplicate" in str(exc).lower() or "unique" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Institution slug already exists.") from exc
        raise
    if not ins.data:
        raise HTTPException(status_code=500, detail="Insert failed.")
    return _row_to_institution(ins.data[0])


@router.get("/{institution_id}", response_model=InstitutionPublic)
async def get_institution(
    institution_id: str,
    supabase: Client = Depends(get_supabase),
    _admin=Depends(require_admin),
):
    res = (
        supabase.table("institutions")
        .select("*")
        .eq("id", institution_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Institution not found.")
    return _row_to_institution(res.data[0])


@router.patch("/{institution_id}", response_model=InstitutionPublic)
async def update_institution(
    institution_id: str,
    body: InstitutionUpdate,
    supabase: Client = Depends(get_supabase),
    _admin=Depends(require_admin),
):
    payload = body.model_dump(exclude_none=True)
    if not payload:
        raise HTTPException(status_code=400, detail="No fields to update.")
    if payload.get("contact_email"):
        payload["contact_email"] = str(payload["contact_email"])
    if payload.get("name"):
        payload["slug"] = slugify(payload["name"])
    res = (
        supabase.table("institutions")
        .update(payload)
        .eq("id", institution_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Institution not found.")
    return _row_to_institution(res.data[0])


@router.post("/{institution_id}/cohorts", response_model=CohortPublic, status_code=201)
async def create_cohort(
    institution_id: str,
    body: CohortCreate,
    supabase: Client = Depends(get_supabase),
    _admin=Depends(require_admin),
):
    inst = (
        supabase.table("institutions")
        .select("id")
        .eq("id", institution_id)
        .limit(1)
        .execute()
    )
    if not inst.data:
        raise HTTPException(status_code=404, detail="Institution not found.")
    payload = body.model_dump()
    if payload.get("graduation_date"):
        payload["graduation_date"] = str(payload["graduation_date"])
    payload["institution_id"] = institution_id
    ins = supabase.table("cohorts").insert(payload).execute()
    if not ins.data:
        raise HTTPException(status_code=500, detail="Cohort insert failed.")
    return _row_to_cohort(ins.data[0])


@router.post("/{institution_id}/cohorts/{cohort_id}/import-csv", response_model=CohortImportResponse)
async def import_cohort_csv(
    institution_id: str,
    cohort_id: str,
    file: UploadFile = File(...),
    supabase: Client = Depends(get_supabase),
    admin=Depends(require_admin),
):
    """Bulk-create invite tokens for graduating students (CSV: Phone, Email, Full Name)."""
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

    raw = await _read_csv(file)
    invites_created = 0
    members_linked = 0
    skipped = 0
    errors: list[str] = []

    def _process() -> CohortImportResponse:
        nonlocal invites_created, members_linked, skipped
        for row_num, result in iter_cohort_csv_rows(raw):
            if isinstance(result, str):
                errors.append(result)
                skipped += 1
                continue
            row = result
            user_res = (
                supabase.table("users")
                .select("id")
                .eq("phone", row.phone)
                .limit(1)
                .execute()
            )
            if user_res.data:
                uid = user_res.data[0]["id"]
                supabase.table("institution_members").upsert(
                    {
                        "institution_id": institution_id,
                        "user_id": uid,
                        "cohort_id": cohort_id,
                        "role": "student",
                        "status": "active",
                    },
                    on_conflict="institution_id,user_id",
                ).execute()
                members_linked += 1
                continue
            create_invite_row(
                institution_id=institution_id,
                cohort_id=cohort_id,
                phone=row.phone,
                email=str(row.email) if row.email else None,
                full_name=row.full_name,
                created_by_user_id=admin.get("id"),
                supabase=supabase,
            )
            invites_created += 1
        return CohortImportResponse(
            invites_created=invites_created,
            members_linked=members_linked,
            skipped=skipped,
            errors=errors[:50],
        )

    return await run_in_threadpool(_process)


@router.post("/{institution_id}/cohorts/{cohort_id}/batch-match", response_model=BatchMatchCohortResponse)
async def batch_match_cohort(
    institution_id: str,
    cohort_id: str,
    supabase: Client = Depends(get_supabase),
    _admin=Depends(require_admin),
):
    """Run matching for all active students in a cohort (graduate pipeline)."""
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
    result = await run_cohort_batch_match(cohort_id, supabase)
    return BatchMatchCohortResponse(cohort_id=cohort_id, **result)


@router.post("/{institution_id}/staff", status_code=201)
async def assign_staff(
    institution_id: str,
    body: AssignCounselorBody,
    supabase: Client = Depends(get_supabase),
    _admin=Depends(require_admin),
):
    if body.role not in {"counselor", "admin"}:
        raise HTTPException(status_code=400, detail="Staff role must be counselor or admin.")
    inst = (
        supabase.table("institutions")
        .select("id")
        .eq("id", institution_id)
        .limit(1)
        .execute()
    )
    if not inst.data:
        raise HTTPException(status_code=404, detail="Institution not found.")
    supabase.table("institution_members").upsert(
        {
            "institution_id": institution_id,
            "user_id": body.user_id,
            "role": body.role,
            "status": "active",
        },
        on_conflict="institution_id,user_id",
    ).execute()
    return {"status": "ok", "user_id": body.user_id, "role": body.role}
