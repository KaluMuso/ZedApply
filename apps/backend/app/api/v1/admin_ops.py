"""Ops endpoints for n8n automation (hourly-batched error alerts).

POST /admin/ops/error-alert is the target of the n8n central error
handler (infra/n8n/error_handler.json). Every workflow failure fires it,
but the alert is enqueued with an idempotency key bucketed to the UTC
hour — enqueue_notification's dedup then guarantees at most ONE WhatsApp
alert per workflow per hour no matter how many executions fail.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field

from app.api.v1.admin_ingest import _require_cron_auth
from app.core.config import Settings, get_settings
from app.core.deps import get_supabase
from app.services.notification_queue import enqueue_notification

router = APIRouter(prefix="/admin/ops", tags=["Admin Ops"])


class OpsErrorAlertRequest(BaseModel):
    """One failed n8n execution, as reported by the central error handler."""

    workflow: str = Field(..., min_length=1, max_length=200)
    node: str | None = Field(None, max_length=200)
    error: str = Field(..., min_length=1, max_length=2000)
    execution_id: str | None = Field(None, max_length=64)


logger = logging.getLogger(__name__)

class OpsErrorAlertResponse(BaseModel):
    queued: bool
    queue_id: str


def _hour_bucket_key(workflow: str) -> str:
    """One alert per workflow per ``ops_alert_bucket_hours`` (default 6h)."""
    now = datetime.now(timezone.utc)
    width = max(1, int(get_settings().ops_alert_bucket_hours or 1))
    bucket_hour = now.hour - (now.hour % width)
    hour = now.replace(hour=bucket_hour).strftime("%Y-%m-%dT%H")
    return f"n8n-errors-{workflow}-{hour}"


@router.post("/error-alert", response_model=OpsErrorAlertResponse)
async def ops_error_alert(
    body: OpsErrorAlertRequest,
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Queue an hourly-deduped WhatsApp ops alert for a failing workflow.

    ``queued`` is False when this hour's alert for the workflow already
    exists (the notification_queue idempotency_key matched) — the caller
    can fire this for every failure without spamming the operator.
    """
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    idempotency_key = _hour_bucket_key(body.workflow)
    existing = (
        supabase.table("notification_queue")
        .select("id")
        .eq("idempotency_key", idempotency_key)
        .limit(1)
        .execute()
    )
    already_queued = bool(existing.data)
    if not settings.admin_alert_phone:
        logger.warning("ops error alert not queued: ADMIN_ALERT_PHONE is not set")
        return OpsErrorAlertResponse(queued=False, queue_id="")

    message = (
        f"⚠️ n8n failures this hour for {body.workflow} — "
        f"first: {body.error[:200]} (see n8n executions)"
    )
    queue_id = await enqueue_notification(
        supabase,
        body=message,
        message_type="ops_alert",
        phone=settings.admin_alert_phone,
        idempotency_key=idempotency_key,
        metadata={
            "workflow": body.workflow,
            "node": body.node,
            "execution_id": body.execution_id,
        },
    )
    return OpsErrorAlertResponse(queued=not already_queued, queue_id=str(queue_id))
