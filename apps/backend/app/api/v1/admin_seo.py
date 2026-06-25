"""Admin SEO / Google Search Console monitoring."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Header

from app.core.admin_auth import require_cron_api_key
from app.core.config import Settings, get_settings
from app.core.deps import get_supabase, require_admin
from app.schemas.seo_gsc import (
    GscHealthResponse,
    GscSnapshotListResponse,
    GscSnapshotResponse,
    IndexationAuditResponse,
)
from app.services.gsc_client import (
    GscConfig,
    fetch_search_analytics_by_page,
    fetch_sitemap_stats,
    gsc_configured,
)
from app.services.seo_indexation_audit import (
    build_gsc_health,
    run_indexation_audit,
    snapshot_from_audit,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/seo", tags=["Admin SEO"])


def _gsc_settings(settings: Settings) -> tuple[str, str]:
    return settings.gsc_service_account_json, settings.gsc_site_url


async def _persist_snapshot(
    *,
    supabase,
    settings: Settings,
) -> GscSnapshotResponse:
    sa_json, site_url = _gsc_settings(settings)
    audit = await run_indexation_audit(service_account_json=sa_json, site_url=site_url)
    configured = gsc_configured(sa_json, site_url)
    sitemap_stats: list[dict] = []
    coverage: dict = {}
    if configured:
        try:
            config = GscConfig(service_account_json=sa_json, site_url=site_url)
            sitemap_stats = await fetch_sitemap_stats(config)
            _, coverage = await fetch_search_analytics_by_page(config)
        except Exception as exc:
            audit.errors.append(f"snapshot extras: {exc}")

    payload = snapshot_from_audit(
        audit,
        configured=configured,
        sitemap_stats=sitemap_stats,
        coverage=coverage,
    )
    inserted = supabase.table("seo_gsc_snapshots").insert(payload).execute()
    row = (inserted.data or [{}])[0]
    return GscSnapshotResponse(
        id=str(row.get("id", "")),
        captured_at=str(row.get("captured_at", audit.audited_at)),
        site_url=audit.site_url,
        configured=configured,
        impressions=audit.impressions_total_28d,
        clicks=audit.clicks_total_28d,
        orphan_count=int(payload["orphan_count"]),
        coverage=coverage,
    )


@router.get("/gsc-health", response_model=GscHealthResponse)
async def seo_gsc_health(
    _admin: dict = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """GSC connectivity + sitemap submission stats (read-only service account)."""
    sa_json, site_url = _gsc_settings(settings)
    return await build_gsc_health(service_account_json=sa_json, site_url=site_url)


@router.get("/indexation-audit", response_model=IndexationAuditResponse)
async def seo_indexation_audit(
    _admin: dict = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Compare live hub sitemap vs GSC impressions and internal link coverage."""
    sa_json, site_url = _gsc_settings(settings)
    return await run_indexation_audit(service_account_json=sa_json, site_url=site_url)


@router.get("/snapshots", response_model=GscSnapshotListResponse)
async def list_gsc_snapshots(
    limit: int = 12,
    _admin: dict = Depends(require_admin),
    supabase=Depends(get_supabase),
):
    """Recent stored GSC snapshots (newest first)."""
    rows = (
        supabase.table("seo_gsc_snapshots")
        .select(
            "id, captured_at, site_url, configured, impressions, clicks, "
            "orphan_count, coverage"
        )
        .order("captured_at", desc=True)
        .limit(min(limit, 52))
        .execute()
    )
    snapshots = [
        GscSnapshotResponse(
            id=str(row["id"]),
            captured_at=str(row["captured_at"]),
            site_url=str(row["site_url"]),
            configured=bool(row.get("configured")),
            impressions=row.get("impressions"),
            clicks=row.get("clicks"),
            orphan_count=int(row.get("orphan_count") or 0),
            coverage=row.get("coverage") or {},
        )
        for row in (rows.data or [])
    ]
    return GscSnapshotListResponse(snapshots=snapshots)


@router.post("/snapshots", response_model=GscSnapshotResponse)
async def capture_gsc_snapshot_admin(
    _admin: dict = Depends(require_admin),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Admin UI: run audit and persist snapshot."""
    return await _persist_snapshot(supabase=supabase, settings=settings)


@router.post("/gsc-snapshot", response_model=GscSnapshotResponse)
async def capture_gsc_snapshot_cron(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Weekly n8n cron: run audit and persist snapshot."""
    require_cron_api_key(
        settings,
        admin_api_key=admin_api_key,
        x_admin_api_key=x_admin_api_key,
        ingest_api_key=ingest_api_key,
        x_ingest_api_key=x_ingest_api_key,
    )
    return await _persist_snapshot(supabase=supabase, settings=settings)
