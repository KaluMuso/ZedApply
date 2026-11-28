"""Admin WhatsApp queue monitoring and drain endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings, get_settings
from app.core.deps import get_supabase, require_admin_or_ingest_key
from app.schemas.admin_whatsapp import (
    AdminWhatsAppDashboard,
    AdminWhatsAppQueueDrainResult,
)
from app.services.notification_queue.health_monitor import run_waha_health_check
from app.services.notification_queue.session_gate import (
    SESSION_ALERT_CACHE_KEY,
    fetch_session_status,
    invalidate_session_cache,
)
from app.services.notification_queue.stats import get_whatsapp_dashboard_stats
from app.services.notification_queue.processor import process_pending_notifications

router = APIRouter(prefix="/admin/whatsapp", tags=["Admin WhatsApp"])


@router.get("/dashboard", response_model=AdminWhatsAppDashboard)
async def whatsapp_dashboard(
    _auth=Depends(require_admin_or_ingest_key),
    supabase=Depends(get_supabase),
):
    """WhatsApp delivery metrics, retry queue, dead letters, and WAHA health."""
    data = await get_whatsapp_dashboard_stats(supabase)
    return AdminWhatsAppDashboard(**data)


@router.post("/queue/drain", response_model=AdminWhatsAppQueueDrainResult)
async def drain_whatsapp_queue(
    _auth=Depends(require_admin_or_ingest_key),
    supabase=Depends(get_supabase),
    limit: int = Query(50, ge=1, le=200),
):
    """Process due notification_queue items (n8n cron or manual)."""
    counts = await process_pending_notifications(supabase, limit=limit)
    return AdminWhatsAppQueueDrainResult(**counts)


@router.post("/health/check")
async def trigger_waha_health_check(
    _auth=Depends(require_admin_or_ingest_key),
    supabase=Depends(get_supabase),
):
    """Run WAHA health check immediately."""
    return await run_waha_health_check(supabase)


@router.get("/session")
async def waha_session_status(
    _auth=Depends(require_admin_or_ingest_key),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Live WAHA session status (fresh, uncached) plus last down-alert time.

    `status` is WAHA's own state: WORKING, STARTING, SCAN_QR_CODE, STOPPED,
    FAILED, or unreachable / no_session / not_configured. Anything but WORKING
    means queued WhatsApp messages are paused (not lost) — see
    docs/WAHA_RECONNECT.md.
    """
    from app.services.admin_alerts import load_alert_state

    invalidate_session_cache()
    status = await fetch_session_status(settings)
    alert = load_alert_state(supabase, SESSION_ALERT_CACHE_KEY)
    return {**status, "last_down_alert_at": alert.get("last_alert_at")}
