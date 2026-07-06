"""Admin automation monitoring endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from fastapi.security import HTTPAuthorizationCredentials

from app.core.admin_auth import _cron_key_matches, require_cron_api_key
from app.core.config import Settings, get_settings
from app.core.deps import get_supabase, require_admin_or_ingest_key, security_optional
from app.services.automation_health import build_automation_status

router = APIRouter(prefix="/admin/automation", tags=["Admin Automation"])


@router.get("/status")
async def automation_status(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_optional),
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Automation health: infra checks, delivery ledger stats, catalog of crons.

    Auth: n8n cron key (INGEST_API_KEY / ADMIN_API_KEY headers, unchanged) OR
    an admin Bearer JWT — the admin dashboard's Service health tiles read
    this endpoint with the same token as the rest of the Overview tab.
    """
    if not _cron_key_matches(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    ):
        if credentials is not None:
            # Reuse the shared admin-JWT-or-ingest-key dependency logic.
            await require_admin_or_ingest_key(
                credentials=credentials,
                ingest_api_key=None,
                x_ingest_api_key=None,
                settings=settings,
                supabase=supabase,
            )
        else:
            # Preserve the original 401 for missing/invalid service keys.
            require_cron_api_key(
                settings,
                admin_api_key=admin_api_key,
                x_admin_api_key=x_admin_api_key,
                ingest_api_key=ingest_api_key,
                x_ingest_api_key=x_ingest_api_key,
            )
    return await build_automation_status(supabase, settings)
