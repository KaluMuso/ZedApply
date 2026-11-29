"""Admin growth automation endpoints (n8n cron targets)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Header, Query

from app.api.v1.admin_ingest import _require_cron_auth
from app.core.config import Settings, get_settings
from app.core.deps import get_supabase
from app.services.daily_digest import (
    run_email_weekly_digest,
    run_whatsapp_weekly_digest,
)
from app.services.growth_insights import fetch_growth_insights
from app.services.user_retention import (
    RetentionTier,
    run_referral_weekly_digest,
    run_retention_campaign,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/growth", tags=["Admin Growth"])


@router.get("/insights", operation_id="admin_growth_get_insights")
async def get_growth_insights(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Behavior-based market insights for n8n content automation."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await fetch_growth_insights(supabase)


@router.post("/trigger-weekly-digest-email")
async def trigger_weekly_digest_email(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Monday 08:00 cron: weekly email digests for alert_frequency=weekly users."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_email_weekly_digest(supabase)


@router.post("/trigger-weekly-digest-whatsapp")
async def trigger_weekly_digest_whatsapp(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Monday 08:00 cron: weekly WhatsApp digests for Starter+ weekly users."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_whatsapp_weekly_digest(supabase)


@router.post("/trigger-retention")
async def trigger_retention_campaign(
    tier: RetentionTier = Query(..., description="Inactive tier: 3d, 7d, 14d, or 30d"),
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Re-engage users inactive for the specified period."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_retention_campaign(supabase, tier=tier)


@router.post("/trigger-referral-weekly")
async def trigger_referral_weekly(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Monday cron: referral nudge with stats and invite link."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_referral_weekly_digest(supabase)
