"""Admin automation monitoring endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header

from app.api.v1.admin_ingest import _require_cron_auth
from app.core.config import Settings, get_settings
from app.core.deps import get_supabase
from app.services.automation_health import build_automation_status

router = APIRouter(prefix="/admin/automation", tags=["Admin Automation"])


@router.get("/status")
async def automation_status(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Automation health: infra checks, delivery ledger stats, catalog of crons."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await build_automation_status(supabase, settings)
