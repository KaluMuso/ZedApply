"""Admin WhatsApp queue monitoring and drain endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.deps import get_supabase, require_admin_or_ingest_key
from app.schemas.admin_whatsapp import (
    AdminWhatsAppDashboard,
    AdminWhatsAppQueueDrainResult,
    OperatorAlertRequest,
    OperatorAlertResponse,
)
from app.services.notification_queue.health_monitor import run_waha_health_check
from app.services.notification_queue.stats import get_whatsapp_dashboard_stats
from app.services.notification_queue.processor import process_pending_notifications
from app.services.whatsapp import queue_operator_alert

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


@router.post("/operator-alert", response_model=OperatorAlertResponse)
async def send_operator_alert(
    body: OperatorAlertRequest,
    _auth=Depends(require_admin_or_ingest_key),
):
    """Queue an operator/admin WhatsApp alert (n8n Sentry, error handler, etc.)."""
    result = await queue_operator_alert(
        body.text,
        message_type=body.message_type,
        idempotency_key=body.idempotency_key,
        wait=body.wait,
    )
    if result.get("queued"):
        return OperatorAlertResponse(
            queue_id=result.get("queue_id"),
            status="queued",
        )
    return OperatorAlertResponse(
        queue_id=result.get("queue_id"),
        status="sent",
        waha_message_id=result.get("id"),
    )
