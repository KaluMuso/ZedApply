"""Client analytics events (apply clicks, etc.)."""
from __future__ import annotations

import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.deps import get_current_user_id, get_supabase
from app.services.analytics_events import record_event

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analytics", tags=["Analytics"])

ApplyClickSource = Literal[
    "direct", "source_fallback", "enriched", "description_email", "listing_page"
]


class AnalyticsEventCreate(BaseModel):
    event: str = Field(..., max_length=64)
    properties: dict[str, Any] = Field(default_factory=dict)


@router.post("/events", status_code=204)
def track_event(
    body: AnalyticsEventCreate,
    user_id: str = Depends(get_current_user_id),
    supabase=Depends(get_supabase),
):
    """Best-effort product analytics (e.g. apply_click on /matches)."""
    record_event(
        supabase,
        event=body.event,
        properties=body.properties,
        user_id=user_id,
    )
