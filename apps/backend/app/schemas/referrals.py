"""Referral dashboard schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ReferralRewardRow(BaseModel):
    id: str
    reward_type: Literal["matches", "cash", "tier_promo"]
    reward_value: int = Field(description="Ngwee for cash; match count or months otherwise.")
    milestone_count: int
    status: Literal["pending_payout", "credited", "rejected"]
    earned_at: datetime


class ReferralMilestoneProgress(BaseModel):
    reward_type: Literal["matches", "cash", "tier_promo"]
    required_count: int
    reward_value: int
    current_count: int
    progress_pct: int = Field(ge=0, le=100)
    is_active: bool = True


class ReferralDashboardResponse(BaseModel):
    referral_code: str
    trackable_invite_path: str = Field(
        description="API path for click tracking; prepend NEXT_PUBLIC_API_URL on the client."
    )
    clicks_count: int = 0
    signups_count: int = 0
    qualified_count: int = 0
    paid_referrals_count: int = 0
    referral_match_bonus: int = 0
    rewards: list[ReferralRewardRow] = Field(default_factory=list)
    milestones: list[ReferralMilestoneProgress] = Field(default_factory=list)
