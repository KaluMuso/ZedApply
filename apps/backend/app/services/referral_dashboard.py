"""Authenticated referral dashboard aggregation."""
from __future__ import annotations

from supabase import Client

from app.schemas.referrals import (
    ReferralDashboardResponse,
    ReferralMilestoneProgress,
    ReferralRewardRow,
)
from app.services.referral import count_referral_qualified, count_referral_signups


def _count_referral_clicks(referrer_user_id: str, supabase: Client) -> int:
    res = (
        supabase.table("referral_clicks")
        .select("id", count="exact")
        .eq("referrer_user_id", referrer_user_id)
        .execute()
    )
    if res.count is not None:
        return int(res.count)
    return len(res.data or [])


def _count_paid_referrals(referrer_user_id: str, supabase: Client) -> int:
    # referral_events has two FKs to users (referrer_user_id + referred_user_id),
    # so a users!inner embed is ambiguous ("more than one relationship was
    # found for 'referral_events' and 'users'") — the error behind the 500s on
    # /referrals/dashboard. Avoid the embed entirely with two single-table
    # queries: collect this referrer's referred users, then count those with a
    # first payment. A paid referral is the *referred* person having paid.
    events = (
        supabase.table("referral_events")
        .select("referred_user_id")
        .eq("referrer_user_id", referrer_user_id)
        .execute()
    )
    referred_ids = [
        row["referred_user_id"]
        for row in (events.data or [])
        if row.get("referred_user_id")
    ]
    if not referred_ids:
        return 0
    paid = (
        supabase.table("users")
        .select("id", count="exact")
        .in_("id", referred_ids)
        .not_.is_("first_payment_at", "null")
        .execute()
    )
    if paid.count is not None:
        return int(paid.count)
    return len(paid.data or [])


def _progress_pct(current: int, required: int) -> int:
    if required <= 0:
        return 0
    return min(100, int((current / required) * 100))


def build_referral_dashboard(user_id: str, supabase: Client) -> ReferralDashboardResponse:
    """Aggregate referral stats, rewards, and milestone progress for the caller."""
    user_res = (
        supabase.table("users")
        .select("referral_code, referral_match_bonus")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    if not user_res.data:
        return ReferralDashboardResponse(referral_code="", trackable_invite_path="")

    user = user_res.data[0]
    code = (user.get("referral_code") or "").strip().upper()
    trackable_path = f"/referrals/click/{code}" if code else ""

    signups = count_referral_signups(user_id, supabase)
    qualified = count_referral_qualified(user_id, supabase)
    paid_count = _count_paid_referrals(user_id, supabase)
    clicks = _count_referral_clicks(user_id, supabase)

    rewards_res = (
        supabase.table("referral_rewards")
        .select("id, reward_type, reward_value, milestone_count, status, earned_at")
        .eq("user_id", user_id)
        .order("earned_at", desc=True)
        .limit(50)
        .execute()
    )
    rewards = [ReferralRewardRow.model_validate(row) for row in (rewards_res.data or [])]

    config_res = (
        supabase.table("referral_config")
        .select("reward_type, required_count, reward_value, is_active")
        .order("reward_type")
        .execute()
    )
    milestones: list[ReferralMilestoneProgress] = []
    for conf in config_res.data or []:
        r_type = conf["reward_type"]
        required = int(conf["required_count"])
        current = paid_count if r_type == "cash" else signups
        toward_next = (current % required) if required and current > 0 else current
        if required and current > 0 and current % required == 0:
            toward_next = required
        milestones.append(
            ReferralMilestoneProgress(
                reward_type=r_type,
                required_count=required,
                reward_value=int(conf["reward_value"]),
                current_count=current,
                progress_pct=_progress_pct(toward_next, required),
                is_active=bool(conf.get("is_active", True)),
            )
        )

    return ReferralDashboardResponse(
        referral_code=code,
        trackable_invite_path=trackable_path,
        clicks_count=clicks,
        signups_count=signups,
        qualified_count=qualified,
        paid_referrals_count=paid_count,
        referral_match_bonus=int(user.get("referral_match_bonus") or 0),
        rewards=rewards,
        milestones=milestones,
    )
