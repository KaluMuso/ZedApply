"""Best-effort writer for the analytics_events table.

Centralises the fire-and-forget insert pattern that previously lived
inline in admin.py (`_emit_analytics_event`) and the /analytics router.
Writers must never let an analytics failure bubble into a user-facing
request, so every failure is swallowed at debug level.

The table is backend-only (no RLS, service-role writes, admin reads) —
see migration 024. Columns: event, properties (jsonb), user_id, created_at.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


def record_event(
    supabase,
    *,
    event: str,
    properties: Optional[dict[str, Any]] = None,
    user_id: Optional[str] = None,
) -> None:
    """Insert one analytics_events row. Never raises."""
    try:
        supabase.table("analytics_events").insert(
            {
                "event": event,
                "properties": properties or {},
                "user_id": user_id,
            }
        ).execute()
    except Exception as exc:  # pragma: no cover - logging path
        logger.debug("analytics_events insert failed (%s): %s", event, exc)
