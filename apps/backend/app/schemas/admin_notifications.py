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
    # Skills targeting — ANDs with the audience above (users whose CV has ANY of
    # these skills). Available for any campaign; the main use is sponsored ads.
    target_skills: list[str] | None = Field(None, max_length=25)
    # ── Sponsored ad (paid placement from another company) ────────────────
    is_sponsored: bool = False
    advertiser_name: str | None = Field(None, max_length=120)
    advertiser_logo_url: str | None = Field(None, max_length=512)
    click_url: str | None = Field(None, max_length=1024)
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
        if self.is_sponsored:
            if not (self.advertiser_name or "").strip():
                raise ValueError("advertiser_name is required for a sponsored ad")
            if not (self.click_url or "").strip().lower().startswith(("http://", "https://")):
                raise ValueError("click_url must be a valid http(s) URL for a sponsored ad")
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
    is_sponsored: bool = False
    advertiser_name: str | None = None
    clicks: int = 0


class AdminNotificationCampaignList(BaseModel):
    campaigns: list[AdminNotificationCampaignSummary]
