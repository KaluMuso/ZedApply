"""Admin broadcast notification schemas."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.subscription import SubscriptionTier


class NotificationTargetAudience(str, Enum):
    all = "all"
    tier = "tier"
    # Segments carried by segment_value rather than target_tier.
    location = "location"          # users.location contains segment_value
    activity = "activity"          # "active" | "dormant" (last_active_at)
    alert_frequency = "alert_frequency"  # "daily" | "weekly" | "instant"


# Audiences whose specific value is carried by segment_value (not target_tier).
_SEGMENT_AUDIENCES = {
    NotificationTargetAudience.location,
    NotificationTargetAudience.activity,
    NotificationTargetAudience.alert_frequency,
}


class AdminNotificationCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    body: str = Field(..., min_length=1, max_length=500)
    url: str | None = Field(None, max_length=512)
    target_audience: NotificationTargetAudience
    target_tier: SubscriptionTier | None = None
    # The concrete value for a segment audience (province name, "active" /
    # "dormant", "daily" / "weekly"). Ignored for all/tier.
    segment_value: str | None = Field(None, max_length=100)
    scheduled_at: datetime | None = None

    @model_validator(mode="after")
    def _validate_audience(self) -> AdminNotificationCreate:
        aud = self.target_audience
        if aud == NotificationTargetAudience.tier and self.target_tier is None:
            raise ValueError("target_tier is required when target_audience is tier")
        if aud != NotificationTargetAudience.tier and self.target_tier is not None:
            raise ValueError("target_tier is only valid when target_audience is tier")
        if aud in _SEGMENT_AUDIENCES and not (self.segment_value or "").strip():
            raise ValueError(f"segment_value is required when target_audience is {aud.value}")
        if aud not in _SEGMENT_AUDIENCES and self.segment_value is not None:
            raise ValueError("segment_value is only valid for a segment audience")
        return self


class AdminNotificationCreateResponse(BaseModel):
    campaign_id: str
    status: Literal["scheduled", "sending", "completed"]
    target_audience: NotificationTargetAudience
    target_tier: SubscriptionTier | None = None
    segment_value: str | None = None
    recipients_queued: int
    scheduled_at: datetime | None = None
    message: str


class AdminNotificationDispatchResponse(BaseModel):
    campaigns_processed: int
    recipients_sent: int
    recipients_skipped: int = 0
    recipients_failed: int


class AdminNotificationCampaignSummary(BaseModel):
    id: str
    title: str
    status: Literal[
        "pending", "scheduled", "sending", "completed", "failed", "cancelled"
    ]
    target_audience: NotificationTargetAudience
    target_tier: SubscriptionTier | None = None
    segment_value: str | None = None
    created_at: datetime
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    recipients_queued: int = 0
    recipients_sent: int = 0
    recipients_skipped: int = 0
    recipients_failed: int = 0


class AdminNotificationCampaignList(BaseModel):
    campaigns: list[AdminNotificationCampaignSummary]
