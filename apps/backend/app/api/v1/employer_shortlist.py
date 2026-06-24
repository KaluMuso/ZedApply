"""Employer shortlist credits + job matched-candidate unlocks."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.deps import get_current_user_id, get_supabase
from app.core.employer_tier_gating import load_employer_membership
from app.core.rate_limit import limiter
from app.schemas.employer import (
    EMPLOYER_SHORTLIST_PACK_CREDITS,
    EMPLOYER_SHORTLIST_PACK_PRICE_NGWEE,
    EmployerShortlistCheckoutResponse,
    EmployerShortlistCreditsResponse,
    EmployerShortlistVerifyPaymentBody,
    EmployerShortlistVerifyPaymentResponse,
    JobShortlistResponse,
    UnlockShortlistCandidateResponse,
)
from app.services.employer_job_shortlist import (
    list_job_shortlist,
    unlock_job_shortlist_candidate,
)
from app.services.employer_shortlist_billing import (
    build_shortlist_pack_reference,
    verify_employer_shortlist_lenco_payment,
)
from app.services.employer_shortlist_credits import get_shortlist_wallet

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employers", tags=["Employers"])

_BILLING_ROLES = frozenset({"owner", "admin"})
_SHORTLIST_ROLES = frozenset({"owner", "admin", "recruiter"})


async def _employer_context(user_id: str, supabase) -> tuple[str, dict, dict]:
    employer_id, employer, seat = await load_employer_membership(user_id, supabase)
    return employer_id, employer, seat


def _assert_role(seat: dict, allowed: frozenset[str], detail: str) -> None:
    if seat.get("role") not in allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


@router.get("/me/shortlist-credits", response_model=EmployerShortlistCreditsResponse)
async def get_shortlist_credits(
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    employer_id, _, _ = await _employer_context(user_id, supabase)
    wallet = get_shortlist_wallet(supabase, employer_id)
    return EmployerShortlistCreditsResponse(
        credits_balance=int(wallet.get("credits_balance") or 0),
        credits_purchased_total=int(wallet.get("credits_purchased_total") or 0),
    )


@router.post("/me/shortlist-credits/checkout", response_model=EmployerShortlistCheckoutResponse)
@limiter.limit("10/minute")
async def checkout_shortlist_credits(
    request: Request,
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    del request
    employer_id, _, seat = await _employer_context(user_id, supabase)
    _assert_role(seat, _BILLING_ROLES, "Only owners and admins can purchase shortlist credits")

    settings = get_settings()
    if not settings.lenco_public_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Payments are not configured",
        )

    ts = int(datetime.now(timezone.utc).timestamp())
    reference = build_shortlist_pack_reference(employer_id, ts)
    return EmployerShortlistCheckoutResponse(
        reference=reference,
        amount_ngwee=EMPLOYER_SHORTLIST_PACK_PRICE_NGWEE,
        credits=EMPLOYER_SHORTLIST_PACK_CREDITS,
        public_key=settings.lenco_public_key,
    )


@router.post(
    "/me/shortlist-credits/verify-payment",
    response_model=EmployerShortlistVerifyPaymentResponse,
    responses={202: {"model": EmployerShortlistVerifyPaymentResponse}},
)
@limiter.limit("10/minute")
async def verify_shortlist_payment(
    request: Request,
    body: EmployerShortlistVerifyPaymentBody = Body(...),
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    del request
    employer_id, _, seat = await _employer_context(user_id, supabase)
    _assert_role(seat, _BILLING_ROLES, "Billing access denied")

    status_code, payload = await verify_employer_shortlist_lenco_payment(
        supabase,
        employer_id=employer_id,
        user_id=user_id,
        reference=body.reference.strip(),
    )
    if status_code == 402:
        raise HTTPException(status_code=402, detail=payload.get("detail"))
    if status_code == 403:
        raise HTTPException(status_code=403, detail=payload.get("detail"))
    if status_code == 502:
        raise HTTPException(status_code=502, detail=payload.get("detail"))

    response = EmployerShortlistVerifyPaymentResponse(**payload)
    if status_code == 202:
        return JSONResponse(status_code=202, content=response.model_dump())
    return response


@router.get("/jobs/{job_id}/shortlist", response_model=JobShortlistResponse)
async def get_job_shortlist(
    job_id: str,
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    employer_id, _, seat = await _employer_context(user_id, supabase)
    if seat.get("role") == "viewer":
        raise HTTPException(status_code=403, detail="Viewers cannot access shortlists")
    return await list_job_shortlist(
        supabase,
        employer_id=employer_id,
        job_id=job_id,
    )


@router.post(
    "/jobs/{job_id}/shortlist/{candidate_id}/unlock",
    response_model=UnlockShortlistCandidateResponse,
)
@limiter.limit("60/hour")
async def unlock_shortlist_candidate(
    request: Request,
    job_id: str,
    candidate_id: str,
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    del request
    employer_id, _, seat = await _employer_context(user_id, supabase)
    _assert_role(seat, _SHORTLIST_ROLES, "Your role cannot unlock candidates")
    return await unlock_job_shortlist_candidate(
        supabase,
        employer_id=employer_id,
        job_id=job_id,
        candidate_user_id=candidate_id,
        unlocked_by_user_id=user_id,
    )
