"""Automation metrics — success/failure counters for growth crons."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from supabase import Client

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_automation_success(supabase: Client, name: str, *, count: int = 1) -> None:
    try:
        row = (
            supabase.table("automation_metrics")
            .select("success_count")
            .eq("name", name)
            .limit(1)
            .execute()
        )
        current = int((row.data or [{}])[0].get("success_count") or 0)
        supabase.table("automation_metrics").update(
            {
                "success_count": current + count,
                "last_success_at": _now_iso(),
                "updated_at": _now_iso(),
            }
        ).eq("name", name).execute()
    except Exception:
        logger.warning("automation_metrics success write failed name=%s", name, exc_info=True)


def record_automation_failure(
    supabase: Client, name: str, error: str, *, count: int = 1
) -> None:
    try:
        row = (
            supabase.table("automation_metrics")
            .select("failure_count")
            .eq("name", name)
            .limit(1)
            .execute()
        )
        current = int((row.data or [{}])[0].get("failure_count") or 0)
        supabase.table("automation_metrics").update(
            {
                "failure_count": current + count,
                "last_failure_at": _now_iso(),
                "last_error": (error or "")[:500],
                "updated_at": _now_iso(),
            }
        ).eq("name", name).execute()
    except Exception:
        logger.warning("automation_metrics failure write failed name=%s", name, exc_info=True)
