"""Unsubscribe tokens/endpoint, email footers, WhatsApp STOP/START, legacy 410."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services import email as email_svc
from app.services import unsubscribe as unsub
from tests._comms_fakes import DB


def test_token_roundtrip_and_tamper_detection():
    t = unsub.make_token("user-1", "email")
    assert unsub.parse_token(t) == ("user-1", "email")
    body, sig = t.split(".")
    assert unsub.parse_token(f"{body}.{sig[:-2]}xx") is None
    forged = unsub.make_token("user-2", "email").split(".")[0] + "." + sig
    assert unsub.parse_token(forged) is None
    assert unsub.parse_token("garbage") is None
    with pytest.raises(ValueError):
        unsub.make_token("u", "sms")


@pytest.fixture
def db_client(client, fake_supabase):
    from app.core.deps import get_supabase
    from main import app

    db = DB({"users": [{"id": "user-1", "email_notifications_enabled": True,
                        "whatsapp_alerts": True}], "consent_log": []})
    app.dependency_overrides[get_supabase] = lambda: db
    yield client, db
    app.dependency_overrides.pop(get_supabase, None)


def test_get_confirm_page_changes_nothing(db_client):
    client, db = db_client
    r = client.get(f"/api/v1/unsubscribe?token={unsub.make_token('user-1')}")
    assert r.status_code == 200 and "<form" in r.text
    assert not db.written("users")


def test_post_unsubscribes_and_logs_consent(db_client):
    client, db = db_client
    r = client.post(f"/api/v1/unsubscribe?token={unsub.make_token('user-1', 'email')}",
                    data={"List-Unsubscribe": "One-Click"})
    assert r.status_code == 200 and "unsubscribed" in r.text.lower()
    assert db.written("users", "update") == [{"email_notifications_enabled": False}]
    assert db.written("consent_log")[0] == {
        "user_id": "user-1", "consent_type": "marketing_email", "granted": False}


def test_post_invalid_token_is_400_and_writes_nothing(db_client):
    client, db = db_client
    r = client.post("/api/v1/unsubscribe?token=" + "x" * 40)
    assert r.status_code == 400 and not db.written("users")


def test_send_adds_footer_and_one_click_headers_only_when_requested():
    sent = []
    with patch.object(email_svc, "_api_ready", return_value=True), \
         patch.object(email_svc.resend.Emails, "send", side_effect=lambda p, *a: sent.append(p)):
        email_svc._send("a@b.zm", "Digest", "<p>hi</p>", unsubscribe_user_id="user-1")
        email_svc._send("a@b.zm", "Receipt", "<p>paid</p>")
    marketing, transactional = sent
    assert "Unsubscribe from these emails" in marketing["html"]
    assert "/api/v1/unsubscribe?token=" in marketing["html"]
    assert marketing["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert "unsubscribe" not in transactional["html"].lower() and "headers" not in transactional


@pytest.mark.asyncio
async def test_daily_digest_uses_inline_html_with_footer_until_template_confirmed():
    with patch.object(email_svc, "_resolve_recipient", new=AsyncMock(return_value=(True, "a@b.zm"))), \
         patch.object(email_svc, "_send", return_value=True) as send, \
         patch.object(email_svc, "_send_with_template", return_value=True) as tpl:
        ok = await email_svc.send_daily_digest_email(
            "user-1", "a@b.zm", "Chanda", [{"job_title": "T", "job_company": "C", "score": 80}],
            None, digest_date="2026-11-29")
    assert ok and not tpl.called
    assert send.call_args.kwargs["unsubscribe_user_id"] == "user-1"


@pytest.mark.asyncio
async def test_receipts_ignore_marketing_opt_out():
    db = DB({"users": [{"email": "a@b.zm", "email_notifications_enabled": False}]})
    ok, addr = await email_svc._resolve_recipient("u", db, transactional=True)
    assert ok and addr == "a@b.zm"
    ok, _ = await email_svc._resolve_recipient("u", db)
    assert not ok


@pytest.mark.asyncio
@pytest.mark.parametrize("text,enabled,reply", [
    ("STOP", False, "unsubscribed"), (" unsubscribe ", False, "unsubscribed"),
    ("start", True, "back on")])
async def test_whatsapp_stop_start(text, enabled, reply):
    db = DB({"users": [{"id": "user-1"}], "consent_log": []})
    with patch("app.services.whatsapp.send_whatsapp_message", new=AsyncMock()) as send:
        res = await unsub.handle_whatsapp_keyword(db, "+260970000001", text)
    assert res in ("stop", "start")
    assert db.written("users", "update") == [{"whatsapp_alerts": enabled}]
    assert reply in send.await_args.args[1].lower()
    assert send.await_args.kwargs["message_type"] == "unsubscribe_ack"


@pytest.mark.asyncio
async def test_whatsapp_other_text_and_unknown_sender_ignored():
    db = DB({"users": [{"id": "user-1"}]})
    assert await unsub.handle_whatsapp_keyword(db, "+26097", "matches") is None
    empty = DB({"users": []})
    with patch("app.services.whatsapp.send_whatsapp_message", new=AsyncMock()) as send:
        assert await unsub.handle_whatsapp_keyword(empty, "+26097", "stop") is None
    send.assert_not_called()


def test_stopped_user_not_eligible_for_whatsapp_digest():
    from app.services.notification_channels import wants_whatsapp_digest

    row = {"preferred_notification_channel": "whatsapp", "subscription_tier": "starter",
           "whatsapp_verified": True, "whatsapp_number": "+260970000001"}
    assert wants_whatsapp_digest(row)
    assert not wants_whatsapp_digest({**row, "whatsapp_alerts": False})


def test_legacy_send_notifications_is_gone(client):
    r = client.post("/api/v1/matches/send-notifications",
                    headers={"INGEST_API_KEY": "test-ingest-key"})
    assert r.status_code == 410
