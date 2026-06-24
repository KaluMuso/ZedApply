"""Touch users.last_active_at on authenticated requests (throttled)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from supabase import Client

logger = logging.getLogger(__name__)

_THROTTLE = timedelta(hours=1)


def touch_user_activity(supabase: Client, user_id: str, *, last_active_at: object) -> None:
    """Best-effort update; skips if touched within the last hour."""
    now = datetime.now(timezone.utc)
    if last_active_at:
        try:
            text = str(last_active_at).replace("Z", "+00:00")
            prev = datetime.fromisoformat(text)
            if prev.tzinfo is None:
                prev = prev.replace(tzinfo=timezone.utc)
            if now - prev.astimezone(timezone.utc) < _THROTTLE:
                return
        except (TypeError, ValueError):
            pass
    try:
        supabase.table("users").update({"last_active_at": now.isoformat()}).eq(
            "id", user_id
        ).execute()
    except Exception:
        logger.debug("touch_user_activity failed user=%s", user_id, exc_info=True)
