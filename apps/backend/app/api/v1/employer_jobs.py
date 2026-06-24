"""Employer portal — pay-per-post job listings."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.deps import get_current_user_id, get_supabase
from app.core.rate_limit import limiter
from app.schemas.employer import (
    EMPLOYER_JOB_POST_PRICE_NGWEE,
    EmployerJobCheckoutResponse,
    EmployerJobCreateBody,
    EmployerJobListResponse,
    EmployerJobRow,
    EmployerJobVerifyPaymentBody,
    EmployerJobVerifyPaymentResponse,
)
from app.services.employer_job_billing import verify_employer_job_lenco_payment
from app.services.employer_jobs import (
    build_job_listing_reference,
    create_employer_job,
    list_employer_jobs,
    load_employer_job,
)
from app.core.employer_tier_gating import load_employer_membership

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employers/jobs", tags=["Employers"])

_BILLING_ROLES = frozenset({"owner", "admin"})
_POST_ROLES = frozenset({"owner", "admin", "recruiter"})


async def _employer_context(user_id: str, supabase) -> tuple[str, dict, dict]:
    employer_id, employer, seat = await load_employer_membership(user_id, supabase)
    return employer_id, employer, seat


def _assert_role(seat: dict, allowed: frozenset[str], detail: str) -> None:
    if seat.get("role") not in allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


@router.post("", response_model=EmployerJobRow, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/hour")
async def post_job(
    request: Request,
    body: EmployerJobCreateBody = Body(...),
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    del request
    employer_id, employer, seat = await _employer_context(user_id, supabase)
    _assert_role(seat, _POST_ROLES, "Your role cannot create job listings")

    return await create_employer_job(
        supabase,
        employer_id=employer_id,
        company_name=employer.get("company_name") or "Employer",
        user_id=user_id,
        body=body,
    )


@router.get("", response_model=EmployerJobListResponse)
async def get_jobs(
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    employer_id, _, _ = await _employer_context(user_id, supabase)
    jobs = list_employer_jobs(supabase, employer_id=employer_id)
    return EmployerJobListResponse(jobs=jobs, total=len(jobs))


@router.post("/{job_id}/checkout", response_model=EmployerJobCheckoutResponse)
@limiter.limit("10/minute")
async def checkout_job(
    request: Request,
    job_id: str,
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    del request
    employer_id, _, seat = await _employer_context(user_id, supabase)
    _assert_role(seat, _BILLING_ROLES, "Only owners and admins can pay for listings")

    job = load_employer_job(supabase, employer_id=employer_id, job_id=job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job listing not found")
    if job.get("listing_paid_at"):
        raise HTTPException(status_code=409, detail="Listing is already published")

    settings = get_settings()
    if not settings.lenco_public_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Payments are not configured",
        )

    ts = int(datetime.now(timezone.utc).timestamp())
    reference = build_job_listing_reference(employer_id, job_id, ts)
    return EmployerJobCheckoutResponse(
        job_id=job_id,
        reference=reference,
        amount_ngwee=EMPLOYER_JOB_POST_PRICE_NGWEE,
        public_key=settings.lenco_public_key,
    )


@router.post(
    "/{job_id}/verify-payment",
    response_model=EmployerJobVerifyPaymentResponse,
    responses={202: {"model": EmployerJobVerifyPaymentResponse}},
)
@limiter.limit("10/minute")
async def verify_job_payment(
    request: Request,
    job_id: str,
    body: EmployerJobVerifyPaymentBody = Body(...),
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    del request
    employer_id, _, seat = await _employer_context(user_id, supabase)
    _assert_role(seat, _BILLING_ROLES, "Billing access denied")

    status_code, payload = await verify_employer_job_lenco_payment(
        supabase,
        employer_id=employer_id,
        user_id=user_id,
        job_id=job_id,
        reference=body.reference.strip(),
    )
    if status_code == 404:
        raise HTTPException(status_code=404, detail=payload.get("detail"))
    if status_code == 402:
        raise HTTPException(status_code=402, detail=payload.get("detail"))
    if status_code == 403:
        raise HTTPException(status_code=403, detail=payload.get("detail"))
    if status_code == 502:
        raise HTTPException(status_code=502, detail=payload.get("detail"))

    response = EmployerJobVerifyPaymentResponse(**payload)
    if status_code == 202:
        return JSONResponse(status_code=202, content=response.model_dump())
    return response
