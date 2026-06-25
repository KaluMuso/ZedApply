"""Institution admin: dashboard, cohorts, bulk CSV import."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from supabase import Client

from app.core.deps import get_current_user_id, get_supabase
from app.schemas.institutions import (
    CohortCreateBody,
    CohortImportResult,
    CohortMemberRow,
    InstitutionCohortRow,
    InstitutionDashboardStats,
)
from app.services.cohort_import import (
    create_import_record,
    insert_cohort_members,
    parse_cohort_csv,
)
from app.services.cohort_onboarding import onboard_cohort_batch
from app.services.institution_analytics import (
    compute_employer_demand_gaps,
    compute_institution_dashboard,
)
from app.services.institution_auth import (
    assert_institution_role,
    load_any_institution_membership,
)

_WRITE_ROLES = frozenset({"owner", "admin", "coordinator"})
_ADMIN_ROLES = frozenset({"owner", "admin"})

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/institutions/me", tags=["Institution Portal"])

_MAX_CSV_BYTES = 5 * 1024 * 1024


@router.get("/dashboard", response_model=InstitutionDashboardStats)
async def get_dashboard(
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    """Placement analytics for the institution admin's primary institution."""
    _, institution, _ = await load_any_institution_membership(user_id, supabase)
    return await compute_institution_dashboard(
        supabase,
        institution_id=str(institution["id"]),
        institution_name=institution["name"],
    )


@router.get("/demand-gaps")
async def get_demand_gaps(
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    _, institution, _ = await load_any_institution_membership(user_id, supabase)
    gaps = await compute_employer_demand_gaps(
        supabase, institution_id=str(institution["id"])
    )
    return {"items": gaps}


@router.get("/cohorts", response_model=list[InstitutionCohortRow])
async def list_cohorts(
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    _, institution, _ = await load_any_institution_membership(user_id, supabase)
    inst_id = str(institution["id"])
    res = (
        supabase.table("institution_cohorts")
        .select("*")
        .eq("institution_id", inst_id)
        .order("created_at", desc=True)
        .execute()
    )
    rows: list[InstitutionCohortRow] = []
    for row in res.data or []:
        count_res = (
            supabase.table("cohort_members")
            .select("id", count="exact")
            .eq("cohort_id", row["id"])
            .execute()
        )
        member_count = count_res.count if isinstance(count_res.count, int) else 0
        rows.append(InstitutionCohortRow(
            **row,
            member_count=member_count,
        ))
    return rows


@router.post("/cohorts", response_model=InstitutionCohortRow, status_code=status.HTTP_201_CREATED)
async def create_cohort(
    body: CohortCreateBody,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    _, institution, seat = await load_any_institution_membership(user_id, supabase)
    assert_institution_role(seat, _WRITE_ROLES, "Your role cannot create cohorts")

    res = supabase.table("institution_cohorts").insert({
        "institution_id": institution["id"],
        "name": body.name,
        "program_name": body.program_name,
        "graduation_year": body.graduation_year,
        "expected_size": body.expected_size,
        "status": "draft",
    }).execute()
    if not res.data:
        raise HTTPException(status_code=500, detail="Could not create cohort")
    row = res.data[0]
    return InstitutionCohortRow(**row, member_count=0)


@router.post("/cohorts/{cohort_id}/import", response_model=CohortImportResult)
async def import_cohort_csv(
    cohort_id: str,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    """Bulk student upload via CSV (50–1000+ rows)."""
    _, institution, seat = await load_any_institution_membership(user_id, supabase)
    assert_institution_role(seat, _WRITE_ROLES, "Your role cannot import cohorts")

    cohort_res = (
        supabase.table("institution_cohorts")
        .select("id, institution_id, status")
        .eq("id", cohort_id)
        .eq("institution_id", institution["id"])
        .limit(1)
        .execute()
    )
    if not cohort_res.data:
        raise HTTPException(status_code=404, detail="Cohort not found")

    content = await file.read()
    if len(content) > _MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds 5 MB limit")

    rows, parse_errors = parse_cohort_csv(content)
    if parse_errors and not rows:
        return CohortImportResult(
            import_id="",
            cohort_id=cohort_id,
            status="failed",
            row_count=0,
            processed_count=0,
            error_count=len(parse_errors),
            errors=parse_errors[:50],
        )

    import_id = create_import_record(
        supabase,
        cohort_id=cohort_id,
        uploaded_by=user_id,
        filename=file.filename,
        row_count=len(rows),
    )

    supabase.table("institution_cohorts").update({"status": "importing"}).eq(
        "id", cohort_id
    ).execute()

    processed, upsert_errors = insert_cohort_members(
        supabase,
        cohort_id=cohort_id,
        import_id=import_id,
        rows=rows,
    )
    all_errors = parse_errors + upsert_errors
    now = datetime.now(timezone.utc).isoformat()
    final_status = "completed" if processed > 0 else "failed"

    supabase.table("cohort_imports").update({
        "processed_count": processed,
        "error_count": len(all_errors),
        "status": final_status,
        "error_log": all_errors[:100],
        "completed_at": now,
    }).eq("id", import_id).execute()

    supabase.table("institution_cohorts").update({
        "status": "active" if processed > 0 else "draft",
    }).eq("id", cohort_id).execute()

    return CohortImportResult(
        import_id=import_id,
        cohort_id=cohort_id,
        status=final_status,
        row_count=len(rows),
        processed_count=processed,
        error_count=len(all_errors),
        errors=all_errors[:50],
    )


@router.post("/cohorts/{cohort_id}/onboard")
async def trigger_cohort_onboarding(
    cohort_id: str,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    """Create profiles, run matching, and send WhatsApp for pending members."""
    _, institution, seat = await load_any_institution_membership(user_id, supabase)
    assert_institution_role(seat, _ADMIN_ROLES, "Only admins can trigger onboarding")

    cohort_res = (
        supabase.table("institution_cohorts")
        .select("id")
        .eq("id", cohort_id)
        .eq("institution_id", institution["id"])
        .limit(1)
        .execute()
    )
    if not cohort_res.data:
        raise HTTPException(status_code=404, detail="Cohort not found")

    return await onboard_cohort_batch(
        supabase,
        cohort_id=cohort_id,
        institution_id=str(institution["id"]),
        institution_name=institution["name"],
        limit=200,
    )


@router.get("/cohorts/{cohort_id}/members", response_model=list[CohortMemberRow])
async def list_cohort_members(
    cohort_id: str,
    user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    inst_id, institution, _ = await load_any_institution_membership(user_id, supabase)
    del institution
    cohort_check = (
        supabase.table("institution_cohorts")
        .select("id")
        .eq("id", cohort_id)
        .eq("institution_id", inst_id)
        .limit(1)
        .execute()
    )
    if not cohort_check.data:
        raise HTTPException(status_code=404, detail="Cohort not found")

    res = (
        supabase.table("cohort_members")
        .select("*")
        .eq("cohort_id", cohort_id)
        .order("full_name")
        .limit(500)
        .execute()
    )
    return [CohortMemberRow.model_validate(r) for r in (res.data or [])]
