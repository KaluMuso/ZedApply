"""Sentry + ops WhatsApp alerts for Resend API failures (no silent 403s)."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.core.config import Settings

logger = logging.getLogger(__name__)


def report_resend_failure(
    detail: str,
    *,
    context: dict[str, Any] | None = None,
    level: str = "error",
) -> None:
    """Structured ERROR log + Sentry message (fingerprinted for dedup)."""
    logger.error("Resend failure: %s", detail, extra={"resend_context": context or {}})
    try:
        import sentry_sdk

        with sentry_sdk.new_scope() as scope:
            scope.set_tag("resend", "delivery_failure")
            if context:
                scope.set_context("resend", context)
            scope.fingerprint = ["resend-failure", (context or {}).get("code", "unknown")]
            sentry_sdk.capture_message(f"Resend failure: {detail}", level=level)
    except Exception:
        logger.debug("Sentry alert skipped for Resend failure", exc_info=True)


async def queue_resend_ops_whatsapp_alert(
    supabase: Client,
    settings: Settings,
    *,
    summary: str,
) -> str | None:
    """Hour-deduped WhatsApp ops alert when Resend is broken (cannot email)."""
    if not settings.waha_api_url or not settings.admin_alert_phone:
        return None
    from app.services.notification_queue.enqueue import enqueue_notification

    hour = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    idempotency_key = f"resend-ops-alert-{hour}"
    message = f"Resend unhealthy on ZedApply: {summary[:300]}"
    queue_id = await enqueue_notification(
        supabase,
        body=message,
        message_type="resend_ops_alert",
        phone=settings.admin_alert_phone,
        idempotency_key=idempotency_key,
        priority=95,
        metadata={"source": "resend_alerts"},
    )
    return str(queue_id)