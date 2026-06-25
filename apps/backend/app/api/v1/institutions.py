"""Public training institution listing."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase
from app.schemas.institutions import (
    InstitutionType,
    TrainingInstitutionListResponse,
    TrainingInstitutionRow,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/institutions", tags=["Institutions"])

_MAX_LIMIT = 100


@router.get("", response_model=TrainingInstitutionListResponse)
async def list_institutions(
    institution_type: InstitutionType | None = Query(None),
    province: str | None = Query(None, max_length=100),
    verified_only: bool = Query(False),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=_MAX_LIMIT),
    supabase: Client = Depends(get_supabase),
):
    """Public list of TEVETA colleges, trade schools, and training programs."""
    query = supabase.table("training_institutions").select("*", count="estimated")
    if institution_type:
        query = query.eq("institution_type", institution_type.value)
    if province:
        pattern = f"%{province.replace('%', '').strip()}%"
        query = query.ilike("province", pattern)
    if verified_only:
        query = query.eq("is_verified", True)

    query = query.order("name").range(offset, offset + limit - 1)
    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("institutions list failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Institution list is temporarily unavailable.",
        ) from exc

    items = [
        TrainingInstitutionRow.model_validate(row)
        for row in (res.data or [])
    ]
    total = res.count if hasattr(res, "count") and isinstance(res.count, int) else len(items)
    return TrainingInstitutionListResponse(items=items, total=total)


@router.get("/{institution_id}", response_model=TrainingInstitutionRow)
async def get_institution(
    institution_id: str,
    supabase: Client = Depends(get_supabase),
):
    res = (
        supabase.table("training_institutions")
        .select("*")
        .eq("id", institution_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Institution not found")
    return TrainingInstitutionRow.model_validate(res.data[0])
