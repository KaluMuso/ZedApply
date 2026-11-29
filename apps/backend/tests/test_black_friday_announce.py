"""Black Friday 2026 announcement: opt-outs, dedupe, pacing, copy."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services import black_friday_announce as ann
from app.services.black_friday_copy import (
    KIND_EXTENSION,
    KIND_TRIAL,
    WHATSAPP_MAX_CHARS,
    email_content,
    greeting_name,
    whatsapp_text,
)
from app.services.black_friday_trial import CAMPAIGN_KEY, TRIAL_END
from tests.fakes_black_friday import FakeSB

START = datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)  # 10:00 Lusaka


def _user(uid, name="Chanda Mwila", **kw):
    base = {"id": uid, "role": "user", "is_active": True, "full_name": name, "email": f"{uid}@x.zm",
            "phone": "+260971000000", "whatsapp_number": f"+26097{abs(hash(uid)) % 10**7:07d}",
            "whatsapp_verified": True, "whatsapp_alerts": True, "alert_frequency": "daily",
            "email_notifications_enabled": False, "subscription_tier": "professional"}
    base.update(kw)
    return base


def _db(users):
    grants = [{"campaign_key": CAMPAIGN_KEY, "user_id": u["id"], "kind": "trial", "new_tier": "professional",
               "new_expires_at": TRIAL_END.isoformat()} for u in users]
    return FakeSB(users=users, plan_grants=grants, campaign_sends=[], subscriptions=[])


@pytest.fixture
def outbox(monkeypatch):
    box = {"queue": [], "email": []}

    async def fake_enqueue(supabase, **kw):
        box["queue"].append(kw)
        return f"q{len(box['queue'])}"

    def fake_email(to, subject, html, *, idempotency_key):
        box["email"].append({"to": to, "subject": subject, "html": html, "key": idempotency_key})
        return True

    monkeypatch.setattr("app.services.notification_queue.enqueue.enqueue_notification", fake_enqueue)
    monkeypatch.setattr("app.services.email.send_campaign_email", fake_email)
    return box


def _run(db, plan, **kw):
    return asyncio.run(ann.send_announcement(db, plan, start=START, rng=random.Random(1), **kw))


def test_opt_outs_and_invalid_numbers_are_not_messaged(outbox):
    users = [
        _user("ok"),
        _user("muted", alert_frequency="muted", email_notifications_enabled=True),
        _user("wa_off", whatsapp_alerts=False),
        _user("unverified", whatsapp_verified=False),
        _user("badphone", whatsapp_number="0971234567", phone="0971234567"),
        _user("mail", email_notifications_enabled=True),
        _user("mail_off", email_notifications_enabled=False),
        _user("mail_none", email_notifications_enabled=None),
    ]
    db = _db(users)
    plan = ann.plan_announcement(db, granted_only=True)
    assert {r.user_id for r in plan.whatsapp} == {"ok", "mail", "mail_off", "mail_none"}
    assert {r.user_id for r in plan.email} == {"mail"}  # email only when explicitly enabled
    stats = _run(db, plan)
    assert stats["whatsapp_queued"] == 4 and stats["email_sent"] == 1
    assert "unsubscribe" in outbox["email"][0]["html"].lower() or "stop emails" in outbox["email"][0]["html"].lower()


def test_dedupe_never_messages_same_user_twice(outbox):
    db = _db([_user("a", email_notifications_enabled=True), _user("b")])
    _run(db, ann.plan_announcement(db, granted_only=True))
    assert len(outbox["queue"]) == 2 and len(outbox["email"]) == 1
    # second run: plan sees the ledger and has nobody left
    plan2 = ann.plan_announcement(db, granted_only=True)
    assert not plan2.whatsapp and not plan2.email
    _run(db, plan2)
    # even a stale plan (built before the first run) cannot double-send: claim is UNIQUE
    stale = ann.AnnouncePlan(whatsapp=list(ann.plan_announcement(FakeSB(
        users=db.tables["users"], plan_grants=db.tables["plan_grants"], campaign_sends=[], subscriptions=[]),
        granted_only=True).whatsapp))
    stats = _run(db, stale)
    assert stats["whatsapp_queued"] == 0 and len(outbox["queue"]) == 2


def test_pacing_at_least_25_seconds_apart(outbox):
    db = _db([_user(f"u{i}") for i in range(12)])
    _run(db, ann.plan_announcement(db, granted_only=True))
    times = [q["send_after"] for q in outbox["queue"]]
    assert times[0] == START
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    assert len(gaps) == 11 and min(gaps) >= 25.0 and max(gaps) <= 30.0
    assert all(q["message_type"] == "campaign_black_friday" for q in outbox["queue"])
    assert len({q["idempotency_key"] for q in outbox["queue"]}) == 12


def test_quiet_hours_at_scheduled_time_skip(outbox):
    night = datetime(2026, 11, 29, 21, 0, tzinfo=timezone.utc)  # 23:00 Lusaka, default quiet hours
    db = _db([_user("q")])
    stats = asyncio.run(ann.send_announcement(db, ann.plan_announcement(db, granted_only=True), start=night))
    assert stats["whatsapp_queued"] == 0 and stats["whatsapp_skipped"] == 1 and not outbox["queue"]


def test_enqueue_failure_releases_claim_for_retry(outbox, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("queue down")

    monkeypatch.setattr("app.services.notification_queue.enqueue.enqueue_notification", boom)
    db = _db([_user("a")])
    stats = _run(db, ann.plan_announcement(db, granted_only=True))
    assert stats["whatsapp_queued"] == 0 and db.tables["campaign_sends"] == []


def test_dry_run_sends_nothing_and_masks_names(outbox, capsys):
    db = _db([_user("a", name="Chanda Mwila", email_notifications_enabled=True), _user("b", name="N/A")])
    spec = importlib.util.spec_from_file_location("bf_ann", Path(__file__).parents[1] / "scripts" / "black_friday_announce.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main([], supabase=db) == 0
    out = capsys.readouterr().out
    report = json.loads(out)
    assert report["mode"] == "DRY-RUN" and report["whatsapp_recipients"] == 2 and report["email_recipients"] == 1
    assert "Chanda" not in out and "Mwila" not in out and "@x.zm" not in out and "+260" not in out
    assert "C***" in out and "Hi there," in out  # placeholder 'N/A' -> neutral greeting
    assert not outbox["queue"] and not outbox["email"] and db.tables["campaign_sends"] == []


def test_apply_refused_outside_daytime_window(outbox, monkeypatch):
    spec = importlib.util.spec_from_file_location("bf_ann2", Path(__file__).parents[1] / "scripts" / "black_friday_announce.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "inside_send_window", lambda now: False)
    assert mod.main(["--apply"], supabase=_db([_user("a")])) == 2
    assert not outbox["queue"]


def test_placeholder_names_and_copy_limits():
    for bad in (None, "", "N/A", "n/a", "PROGRESS", "  ", "123", "X", "Averyveryverylongfirstnamethatislong"):
        assert greeting_name(bad) == "there"
    assert greeting_name("chanda mwila") == "chanda" and greeting_name("JOHN BANDA") == "John"
    for name in ("there", "Chanda", "Mwenyaubwino" * 1 + "abcdefgh"):
        assert len(whatsapp_text(name, KIND_TRIAL)) <= WHATSAPP_MAX_CHARS
    ext = whatsapp_text("Chanda", KIND_EXTENSION, plan="Super Standard", until_text="14 June 2027")
    assert len(ext) <= WHATSAPP_MAX_CHARS and "14 June 2027" in ext
    trial = whatsapp_text("Chanda", KIND_TRIAL)
    for needle in ("29 December 2026", "Professional", "125", "STOP"):
        assert needle in trial
    subject, html = email_content("Chanda", KIND_TRIAL)
    assert "29 December" in subject and "Settings" in html and "tailored CV" in html
    assert "<script" not in email_content("<script>", KIND_TRIAL)[1]


def test_draft_doc_matches_code_copy():
    doc = (Path(__file__).parents[3] / "docs/campaigns/black_friday_2026.md").read_text()
    assert whatsapp_text("{name}", KIND_TRIAL) in doc
    assert email_content("x", KIND_TRIAL)[0] in doc


def test_announce_spacing_clears_master_pacing_gap_and_is_not_bypassed():
    """Master's 1:1 pacing defers sends closer than whatsapp_send_min_gap_seconds (default 20 s).
    Our own 25 s spacing must clear that default so the dispatcher never re-paces announcements,
    and the announcement type must not be a pacing bypass (so the daily cap still applies)."""
    from app.core.config import Settings
    from app.services.notification_queue.pacing import is_pacing_bypass

    default_gap = Settings(supabase_url="x", supabase_key="x", gemini_api_key="x", jwt_secret="x").whatsapp_send_min_gap_seconds
    assert ann.MIN_GAP_SECONDS >= default_gap
    assert not is_pacing_bypass("campaign_black_friday")
