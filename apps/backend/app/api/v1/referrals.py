"""Public referral click tracking and authenticated dashboard."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from app.core.config import get_settings
from app.core.deps import get_current_user_id, get_supabase
from app.schemas.referrals import ReferralDashboardResponse
from app.services.referral_dashboard import build_referral_dashboard
from app.services.referral_tracking import record_referral_click

router = APIRouter(prefix="/referrals", tags=["Referrals"])


@router.get("/click/{referral_ref}")
async def track_referral_click(
    referral_ref: str,
    request: Request,
    supabase=Depends(get_supabase),
):
    """Log referral click and redirect to auth with ref preserved."""
    settings = get_settings()
    base = settings.app_url.rstrip("/")
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    device = request.headers.get("x-device-id")
    record_referral_click(
        supabase,
        referral_ref=referral_ref,
        ip=ip,
        user_agent=ua,
        device_id=device,
        landing_path=str(request.url.path),
    )
    return RedirectResponse(url=f"{base}/auth?ref={referral_ref}", status_code=302)


@router.get("/dashboard", response_model=ReferralDashboardResponse)
async def get_referral_dashboard(
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    """Referral stats, earned rewards, and milestone progress for the caller."""
    return build_referral_dashboard(user_id, supabase)
