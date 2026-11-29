"""Black Friday 2026: trial grant, paid +30 days, idempotency, read-time expiry."""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.core.tier_gating import effective_subscription_tier, resolve_effective_tier
from app.services.black_friday_trial import (
    ACTION_EXTEND,
    ACTION_SKIP,
    ACTION_TRIAL,
    CAMPAIGN_KEY,
    TRIAL_END,
    apply_item,
    build_plan,
    summarize,
)
from tests.fakes_black_friday import FakeSB

NOW = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
PAID_END = datetime(2026, 12, 10, tzinfo=timezone.utc)


def _db() -> FakeSB:
    users = [
        {"id": "free1", "role": "user", "is_active": True, "email": "a@x.zm", "subscription_tier": "free"},
        {"id": "free2", "role": "user", "is_active": True, "email": "b@x.zm", "subscription_tier": "free"},
        {"id": "paid1", "role": "user", "is_active": True, "email": "c@x.zm", "subscription_tier": "starter",
         "subscription_expires_at": PAID_END.isoformat(), "subscription_renews_at": PAID_END.isoformat()},
        {"id": "lapsed", "role": "user", "is_active": True, "email": "d@x.zm", "subscription_tier": "starter",
         "subscription_expires_at": "2026-10-01T00:00:00+00:00"},
        {"id": "admin1", "role": "superadmin", "is_active": True, "email": "o@x.zm", "subscription_tier": "super_standard"},
        {"id": "gone", "role": "user", "is_active": True, "deleted_at": "2026-11-01T00:00:00Z", "subscription_tier": "free"},
        {"id": "off", "role": "user", "is_active": False, "subscription_tier": "free"},
        {"id": "tester", "role": "user", "is_active": True, "email": "qa@example.com", "subscription_tier": "free"},
    ]
    subs = [{"user_id": u["id"], "tier": u["subscription_tier"], "status": "active",
             "current_period_end": u.get("subscription_expires_at")} for u in users if u["id"] != "free2"]
    return FakeSB(users=users, subscriptions=subs, plan_grants=[], campaign_sends=[])


def _actions(plan):
    return {i.user_id: (i.action, i.reason) for i in plan}


def test_plan_classification_and_counts():
    plan = build_plan(_db(), now=NOW)
    a = _actions(plan)
    assert a["free1"][0] == ACTION_TRIAL and a["free2"][0] == ACTION_TRIAL
    assert a["lapsed"][0] == ACTION_TRIAL  # expired paid plan is effectively free
    assert a["paid1"][0] == ACTION_EXTEND
    assert a["admin1"] == (ACTION_SKIP, "admin")
    assert a["gone"] == (ACTION_SKIP, "deleted")
    assert a["off"] == (ACTION_SKIP, "inactive")
    assert a["tester"] == (ACTION_SKIP, "test_account")
    s = summarize(plan)
    assert (s["free_to_trial"], s["paid_plus_30_days"], s["quota_resets"]) == (3, 1, 4)


def test_dry_run_writes_nothing():
    db = _db()
    before = json.dumps(db.tables, sort_keys=True)
    spec = importlib.util.spec_from_file_location("bf_trial", Path(__file__).parents[1] / "scripts" / "black_friday_trial.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main([], supabase=db) == 0
    assert json.dumps(db.tables, sort_keys=True) == before


def test_apply_grants_trial_paid_extension_and_quota_reset():
    db = _db()
    for item in build_plan(db, now=NOW):
        apply_item(db, item, now=NOW)
    users = {u["id"]: u for u in db.tables["users"]}
    subs = {s["user_id"]: s for s in db.tables["subscriptions"]}
    assert users["free1"]["subscription_tier"] == "professional"
    assert users["free1"]["subscription_expires_at"] == TRIAL_END.isoformat()
    assert TRIAL_END.date().isoformat() == "2026-12-29"
    assert subs["free1"]["grant_campaign"] == CAMPAIGN_KEY and subs["free1"]["tier"] == "professional"
    assert subs["free2"]["tier"] == "professional"  # missing subscriptions row is created
    assert users["free1"]["match_quota_window_start"] == NOW.isoformat()
    # paid: keeps plan, +30 days on the current period, no marker
    assert users["paid1"]["subscription_tier"] == "starter"
    assert users["paid1"]["subscription_expires_at"] == (PAID_END + timedelta(days=30)).isoformat()
    assert subs["paid1"]["current_period_end"] == (PAID_END + timedelta(days=30)).isoformat()
    assert "grant_campaign" not in subs["paid1"]
    # skipped accounts untouched
    assert "match_quota_window_start" not in users["admin1"] and users["gone"]["subscription_tier"] == "free"
    kinds = {g["user_id"]: g["kind"] for g in db.tables["plan_grants"]}
    assert kinds["paid1"] == "paid_extension" and kinds["free1"] == "trial"
    assert next(g for g in db.tables["plan_grants"] if g["user_id"] == "lapsed")["prior_tier"] == "starter"


def test_idempotent_second_run_changes_nothing():
    db = _db()
    for item in build_plan(db, now=NOW):
        apply_item(db, item, now=NOW)
    snapshot = json.dumps(db.tables, sort_keys=True)
    second = build_plan(db, now=NOW + timedelta(hours=3))
    assert summarize(second)["free_to_trial"] == 0 and summarize(second)["paid_plus_30_days"] == 0
    for item in second:
        assert apply_item(db, item, now=NOW + timedelta(hours=3)) is False
    assert json.dumps(db.tables, sort_keys=True) == snapshot


def test_ledger_refusal_blocks_double_extension():
    db = _db()
    item = next(i for i in build_plan(db, now=NOW) if i.user_id == "paid1")
    assert apply_item(db, item, now=NOW) is True
    assert apply_item(db, item, now=NOW) is False  # unique ledger row stops a second +30
    paid = next(u for u in db.tables["users"] if u["id"] == "paid1")
    assert paid["subscription_expires_at"] == (PAID_END + timedelta(days=30)).isoformat()


def test_failed_write_rolls_back_ledger():
    db = _db()
    item = next(i for i in build_plan(db, now=NOW) if i.user_id == "free1")
    orig = db.table

    def boom(name):
        q = orig(name)
        if name == "users" and True:
            q.update = lambda row: (_ for _ in ()).throw(RuntimeError("db down"))
        return q

    db.table = boom
    with pytest.raises(RuntimeError):
        apply_item(db, item, now=NOW)
    db.table = orig
    assert db.tables["plan_grants"] == []  # retry stays possible


def test_trial_auto_expires_at_read_time_even_if_cron_never_runs():
    db = _db()
    for item in build_plan(db, now=NOW):
        apply_item(db, item, now=NOW)
    user = next(u for u in db.tables["users"] if u["id"] == "free1")
    sub = next(s for s in db.tables["subscriptions"] if s["user_id"] == "free1")
    during = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    after = datetime(2026, 12, 30, 0, 0, tzinfo=timezone.utc)
    assert effective_subscription_tier(user, now=during) == "professional"
    assert resolve_effective_tier(user, sub, now=during) == "professional"
    # status is still 'active' / tier still 'professional' in the rows: cron has not run
    assert effective_subscription_tier(user, now=after) == "free"
    assert resolve_effective_tier(user, sub, now=after) == "free"


def test_resolve_tier_catches_lapsed_subscription_row_without_user_expiry():
    user = {"subscription_tier": "starter", "subscription_expires_at": None}
    sub = {"tier": "starter", "status": "active", "current_period_end": "2026-07-22T00:00:00+00:00"}
    assert resolve_effective_tier(user, sub, now=NOW) == "free"
    # a manual extension on the users row (expiry in the future) keeps the plan
    user["subscription_expires_at"] = "2027-06-14T00:00:00+00:00"
    assert resolve_effective_tier(user, sub, now=NOW) == "starter"


def test_migration_197_present_and_downgrade_rpc_covers_null_user_expiry():
    sql = (Path(__file__).parents[3] / "infra/supabase/migrations/197_black_friday_trial.sql").read_text()
    for needle in ("plan_grants", "campaign_sends", "match_quota_window_start", "grant_campaign",
                   "COALESCE(u.subscription_expires_at, s.current_period_end)"):
        assert needle in sql
