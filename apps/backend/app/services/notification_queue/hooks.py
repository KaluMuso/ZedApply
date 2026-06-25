"""Post-send side effects after notification_queue delivery succeeds."""
from __future__ import annotations

import logging
from typing import Any

from supabase import Client

from app.services.automation_metrics import record_automation_success

logger = logging.getLogger(__name__)


async def run_post_send_hooks(supabase: Client, row: dict[str, Any]) -> None:
    """Run metadata.post_send actions after WAHA accepts a message."""
    meta = row.get("metadata") or {}
    hook = meta.get("post_send")
    if not isinstance(hook, dict):
        return

    hook_type = hook.get("type")
    try:
        if hook_type == "channel_publish_log":
            payload = hook.get("payload")
            if isinstance(payload, dict):
                supabase.table("channel_publish_log").insert(payload).execute()
        elif hook_type == "automation_success":
            metric = hook.get("metric")
            if isinstance(metric, str) and metric:
                record_automation_success(supabase, metric, count=1)
        elif hook_type == "user_notifications":
            payload = hook.get("payload")
            if isinstance(payload, dict):
                supabase.table("user_notifications").insert(payload).execute()
    except Exception:
        logger.warning(
            "post_send hook failed type=%s queue_id=%s",
            hook_type,
            row.get("id"),
            exc_info=True,
        )
