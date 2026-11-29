"""Black Friday 2026: 30 days of Professional for Free users, +30 days for paid users.

Pure planning (`build_plan`) is separate from writing (`apply_item`) so the CLI
(`scripts/black_friday_trial.py`) can dry-run by default. Nothing here runs on import.

Mechanism: the trial sets users.subscription_tier='professional' and
users.subscription_expires_at=TRIAL_END, and mirrors that on the subscriptions row
(grant_campaign marks it as a free grant). Ending is enforced at read time by
`tier_gating.resolve_effective_tier` (expiry in the past -> free), so it holds even if
the daily downgrade cron misbehaves; the cron then tidies the rows. `plan_grants`
is the audit + idempotency ledger (UNIQUE campaign_key+user_id).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from supabase import Client

from app.core.tier_gating import resolve_effective_tier

logger = logging.getLogger(__name__)

CAMPAIGN_KEY = "black_friday_2026"
TRIAL_TIER = "professional"
EXTENSION_DAYS = 30
# "until 29 December 2026" = through the end of that day in Zambia.
TRIAL_END = datetime(2026, 12, 29, 23, 59, 59, tzinfo=ZoneInfo("Africa/Lusaka")).astimezone(timezone.utc)

TEST_EMAIL_SUFFIXES = ("@example.com", "@example.org", "@test.com", "@zedapply.test", "@mailinator.com")

USER_COLUMNS = (
    "id, role, is_active, deleted_at, email, full_name, subscription_tier, "
    "subscription_expires_at, subscription_renews_at, match_quota_window_start"
)

ACTION_TRIAL = "trial"
ACTION_EXTEND = "paid_extension"
ACTION_SKIP = "skip"


@dataclass
class PlanItem:
    user_id: str
    action: str
    reason: str = ""
    prior: dict[str, Any] = field(default_factory=dict)
    new_expires_at: datetime | None = None
    sub_exists: bool = False


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def skip_reason(user: dict[str, Any]) -> str | None:
    """Why this account is excluded from the campaign (None = eligible)."""
    if user.get("deleted_at"):
        return "deleted"
    if user.get("is_active") is False:
        return "inactive"
    if (user.get("role") or "user") != "user":
        return "admin"
    email = (user.get("email") or "").strip().lower()
    name = (user.get("full_name") or "").strip().lower()
    if email.endswith(TEST_EMAIL_SUFFIXES) or name.startswith("test user") or name == "test":
        return "test_account"
    return None


def classify(
    user: dict[str, Any],
    sub: dict[str, Any] | None,
    *,
    granted_user_ids: set[str],
    now: datetime,
) -> PlanItem:
    uid = str(user["id"])
    prior = {
        "tier": user.get("subscription_tier"),
        "expires_at": user.get("subscription_expires_at"),
        "renews_at": user.get("subscription_renews_at"),
        "sub_tier": (sub or {}).get("tier"),
        "sub_status": (sub or {}).get("status"),
        "period_end": (sub or {}).get("current_period_end"),
        "match_quota_window_start": user.get("match_quota_window_start"),
    }
    reason = skip_reason(user)
    if reason:
        return PlanItem(uid, ACTION_SKIP, reason, prior, sub_exists=sub is not None)
    if uid in granted_user_ids:
        return PlanItem(uid, ACTION_SKIP, "already_granted", prior, sub_exists=sub is not None)

    tier = resolve_effective_tier(user, sub, now=now)
    if tier == "free":
        return PlanItem(uid, ACTION_TRIAL, "", prior, TRIAL_END, sub is not None)

    base = _parse_dt(user.get("subscription_expires_at")) or _parse_dt((sub or {}).get("current_period_end"))
    if base is None:
        return PlanItem(uid, ACTION_SKIP, "paid_without_end_date", prior, sub_exists=sub is not None)
    new_end = max(base, now) + timedelta(days=EXTENSION_DAYS)
    return PlanItem(uid, ACTION_EXTEND, "", prior, new_end, sub is not None)


def _fetch_all(supabase: Client, table: str, columns: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        chunk = supabase.table(table).select(columns).range(offset, offset + 999).execute().data or []
        rows.extend(chunk)
        if len(chunk) < 1000:
            return rows
        offset += 1000


def build_plan(supabase: Client, *, now: datetime | None = None) -> list[PlanItem]:
    current = now or datetime.now(timezone.utc)
    users = _fetch_all(supabase, "users", USER_COLUMNS)
    subs = {
        str(s["user_id"]): s
        for s in _fetch_all(supabase, "subscriptions", "user_id, tier, status, current_period_end")
    }
    granted = {
        str(g["user_id"])
        for g in (
            supabase.table("plan_grants").select("user_id").eq("campaign_key", CAMPAIGN_KEY).execute().data
            or []
        )
    }
    return [classify(u, subs.get(str(u["id"])), granted_user_ids=granted, now=current) for u in users]


def summarize(plan: list[PlanItem]) -> dict[str, Any]:
    skipped: dict[str, int] = {}
    for item in plan:
        if item.action == ACTION_SKIP:
            skipped[item.reason] = skipped.get(item.reason, 0) + 1
    return {
        "users_total": len(plan),
        "free_to_trial": sum(1 for i in plan if i.action == ACTION_TRIAL),
        "paid_plus_30_days": sum(1 for i in plan if i.action == ACTION_EXTEND),
        "quota_resets": sum(1 for i in plan if i.action != ACTION_SKIP),
        "skipped": skipped,
        "trial_ends": TRIAL_END.isoformat(),
    }


def apply_item(supabase: Client, item: PlanItem, *, now: datetime | None = None) -> bool:
    """Write one grant. Ledger row first (UNIQUE lock), compensate if the update fails."""
    if item.action == ACTION_SKIP or item.new_expires_at is None:
        return False
    current = now or datetime.now(timezone.utc)
    end_iso = item.new_expires_at.isoformat()
    tier = TRIAL_TIER if item.action == ACTION_TRIAL else (item.prior.get("tier") or "free")

    ledger = {
        "campaign_key": CAMPAIGN_KEY,
        "user_id": item.user_id,
        "kind": item.action,
        "prior_tier": item.prior.get("tier"),
        "prior_expires_at": item.prior.get("expires_at"),
        "prior_period_end": item.prior.get("period_end"),
        "prior_sub_tier": item.prior.get("sub_tier"),
        "prior_sub_status": item.prior.get("sub_status"),
        "new_tier": tier,
        "new_expires_at": end_iso,
        "quota_window_start": current.isoformat(),
    }
    try:
        supabase.table("plan_grants").insert(ledger).execute()
    except Exception:
        logger.info("plan_grants insert refused (already granted?) user=%s", item.user_id, exc_info=True)
        return False

    try:
        user_update: dict[str, Any] = {
            "subscription_expires_at": end_iso,
            "match_quota_window_start": current.isoformat(),
        }
        sub_update: dict[str, Any] = {"current_period_end": end_iso, "updated_at": current.isoformat()}
        if item.action == ACTION_TRIAL:
            user_update.update({"subscription_tier": TRIAL_TIER, "subscription_renews_at": None})
            sub_update.update(
                {
                    "tier": TRIAL_TIER,
                    "status": "active",
                    "current_period_start": current.isoformat(),
                    "cancelled_at": None,
                    "grant_campaign": CAMPAIGN_KEY,
                }
            )
        elif item.prior.get("renews_at"):
            renews = _parse_dt(item.prior["renews_at"])
            if renews is not None:
                user_update["subscription_renews_at"] = (renews + timedelta(days=EXTENSION_DAYS)).isoformat()
        supabase.table("users").update(user_update).eq("id", item.user_id).execute()
        if item.sub_exists:
            supabase.table("subscriptions").update(sub_update).eq("user_id", item.user_id).execute()
        else:
            supabase.table("subscriptions").insert(
                {"user_id": item.user_id, "current_period_start": current.isoformat(), **{
                    k: v for k, v in sub_update.items() if k != "updated_at"
                }, "tier": tier, "status": "active", "grant_campaign": CAMPAIGN_KEY}
            ).execute()
    except Exception:
        supabase.table("plan_grants").delete().eq("campaign_key", CAMPAIGN_KEY).eq("user_id", item.user_id).execute()
        raise
    return True
