"""Referral broadcast eligibility/pacing, greeting names, instant match alert."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.services import referral_broadcast as rb
from app.services import instant_match_alert as ima
from app.services.names import usable_first_name
from tests._comms_fakes import DB


@pytest.mark.parametrize("raw,expected", [
    ("Mwansa Banda", "Mwansa"), ("N/A", None), ("PROGRESS", None), ("progress", None),
    ("", None), (None, None), ("J", None), ("12345", None), ("Test User", None),
    ("MWANSA BANDA", None), ("Chanda", "Chanda"), ("O'Neil Phiri", "O'Neil"),
])
def test_usable_first_name(raw, expected):
    assert usable_first_name(raw) == expected


def _user(uid, **kw):
    base = dict(id=uid, is_active=True, whatsapp_verified=True, whatsapp_number="+26097000000" + uid[-1],
                phone="+26097000000" + uid[-1], full_name="Mwansa Banda", referral_code="REF" + uid,
                subscription_tier="starter", preferred_notification_channel="whatsapp",
                alert_frequency="daily", whatsapp_alerts=True, quiet_hours_start="00:00",
                quiet_hours_end="00:00", display_timezone="Africa/Lusaka")
    base.update(kw)
    return base


@pytest.mark.asyncio
async def test_broadcast_only_sends_to_eligible_users_and_queues_paced():
    users = [
        _user("u1"),                                              # eligible
        _user("u2", subscription_tier="free"),                    # tier
        _user("u3", preferred_notification_channel="email"),      # channel
        _user("u4", alert_frequency="muted"),                     # muted
        _user("u5", whatsapp_alerts=False),                       # STOP
        _user("u6", quiet_hours_start="00:00", quiet_hours_end="23:59"),  # quiet hours
        _user("u7", full_name="N/A"),                             # placeholder -> neutral
    ]
    db = DB({"users": users, "referral_events": [], "referral_clicks": []})
    with patch.object(rb, "send_whatsapp_message", new=AsyncMock()) as send:
        out = await rb.run_weekly_referral_broadcast(db)
    sent_to = {c.args[0] for c in send.await_args_list}
    assert sent_to == {"+260970000001", "+260970000007"}
    assert out["queued"] == 2 and out["skipped_ineligible"] == 5
    for call in send.await_args_list:
        assert call.kwargs["wait"] is False                      # enqueue only -> paced
        assert call.kwargs["idempotency_key"].startswith("referral_broadcast:")
        assert "Reply STOP" in call.args[1]
    bodies = {c.args[0]: c.args[1] for c in send.await_args_list}
    assert "Hi Mwansa," in bodies["+260970000001"]
    assert "Hi there," in bodies["+260970000007"]


@pytest.mark.asyncio
async def test_broadcast_stops_when_daily_cap_used_up():
    db = DB({"users": [_user("u1"), _user("u2")], "referral_events": [], "referral_clicks": []})
    budget = rb.SendBudget(1)
    with patch.object(rb.SendBudget, "create", new=AsyncMock(return_value=budget)), \
         patch.object(rb, "send_whatsapp_message", new=AsyncMock()) as send:
        out = await rb.run_weekly_referral_broadcast(db)
    assert send.await_count == 1 and out["queued"] == 1


def _match_db(**user_kw):
    return DB(
        {"users": [_user("u1", **user_kw)],
         "notification_queue": [], "user_notifications": [],
         "matches": [{"job_id": "j1", "score": 82, "jobs": {"title": "Accountant", "company": "ZRA"}},
                     {"job_id": "j2", "score": 60, "jobs": {"title": "Clerk", "company": "X"}}]},
        counts={"notification_queue": 0},
    )


@pytest.mark.asyncio
async def test_instant_alert_sent_for_strong_match_and_recorded_for_digest_dedup():
    db = _match_db()
    with patch.object(ima, "send_whatsapp_message", new=AsyncMock()) as send, \
         patch.object(ima, "_fetch_sent_job_ids", new=AsyncMock(return_value=set())), \
         patch.object(ima, "daily_send_budget", new=AsyncMock(return_value=50)):
        ok = await ima.notify_instant_whatsapp_alert("u1", ["j1", "j2"], db)
    assert ok is True
    kw = send.await_args.kwargs
    assert kw["message_type"] == "instant_match_alert" and kw["wait"] is False
    assert kw["idempotency_key"] == "instant_match:u1:j1"
    rec = db.written("user_notifications")[0][0]
    assert rec["job_id"] == "j1" and rec["channel"] == "whatsapp_auto_match"


@pytest.mark.asyncio
@pytest.mark.parametrize("user_kw,sent_today,already,budget", [
    ({"subscription_tier": "free"}, 0, set(), 50),             # paid tiers only
    ({"alert_frequency": "muted"}, 0, set(), 50),
    ({"whatsapp_alerts": False}, 0, set(), 50),
    ({"preferred_notification_channel": "email"}, 0, set(), 50),
    ({"quiet_hours_end": "23:59"}, 0, set(), 50),
    ({}, 1, set(), 50),                                        # max 1 per day
    ({}, 0, {"j1", "j2"}, 50),                                 # already sent
    ({}, 0, set(), 0),                                         # daily cap used up
])
async def test_instant_alert_respects_all_rules(user_kw, sent_today, already, budget):
    db = _match_db(**user_kw)
    db.counts["notification_queue"] = sent_today
    with patch.object(ima, "send_whatsapp_message", new=AsyncMock()) as send, \
         patch.object(ima, "_fetch_sent_job_ids", new=AsyncMock(return_value=already)), \
         patch.object(ima, "daily_send_budget", new=AsyncMock(return_value=budget)):
        assert await ima.notify_instant_whatsapp_alert("u1", ["j1", "j2"], db) is False
    send.assert_not_called()


@pytest.mark.asyncio
async def test_instant_alert_threshold_is_a_setting(monkeypatch):
    monkeypatch.setenv("INSTANT_MATCH_ALERT_MIN_SCORE", "90")
    from app.core.config import get_settings

    get_settings.cache_clear()
    db = _match_db()
    with patch.object(ima, "send_whatsapp_message", new=AsyncMock()) as send, \
         patch.object(ima, "_fetch_sent_job_ids", new=AsyncMock(return_value=set())), \
         patch.object(ima, "daily_send_budget", new=AsyncMock(return_value=50)):
        # fake DB ignores the SQL score filter; the code re-checks the threshold
        assert await ima.notify_instant_whatsapp_alert("u1", ["j1"], db) is False
    send.assert_not_called()
    get_settings.cache_clear()
