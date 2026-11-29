"""OTP reliability: independent channels, cooldown release, fallback, masking,
brand rename, WAHA auto-restart, configurable defaults."""
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services import otp_delivery as od
from app.services.email_delivery import EMAIL_PROVIDER_UNAVAILABLE, EmailDeliveryError
from app.services.otp import default_otp_channel_for_tier
from tests.conftest import FakeSupabaseQuery

PHONE = "+260970000003"


def _email_err():
    return EmailDeliveryError(EMAIL_PROVIDER_UNAVAILABLE)


# --- masking ---------------------------------------------------------------
def test_mask_email_and_phone():
    assert od.mask_email("prosper@gmail.com") == "p*****r@gmail.com"
    assert od.mask_email("a@x.com") == "a*****@x.com"
    assert od.mask_email("nope") is None
    masked = od.mask_phone(PHONE)
    assert masked == "+260******003" and PHONE not in masked


# --- 1. both channels independent ------------------------------------------
@pytest.mark.asyncio
async def test_both_email_fails_whatsapp_delivers():
    with patch.object(od, "send_otp_email", AsyncMock(side_effect=_email_err())), \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=True)), \
         patch.object(od, "send_whatsapp_otp", AsyncMock()) as wa:
        res = await od.send_otp(phone=PHONE, code="123456", channel="both", email="a@b.com")
    assert res.delivered == ["whatsapp"]
    assert res.failed == {"email": EMAIL_PROVIDER_UNAVAILABLE}
    assert not res.fallback_used
    wa.assert_awaited_once()


@pytest.mark.asyncio
async def test_both_whatsapp_fails_email_delivers():
    with patch.object(od, "send_otp_email", AsyncMock()) as em, \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=False)), \
         patch.object(od, "send_whatsapp_otp", AsyncMock()) as wa:
        res = await od.send_otp(phone=PHONE, code="123456", channel="both", email="a@b.com")
    assert res.delivered == ["email"]
    em.assert_awaited_once()
    wa.assert_not_awaited()


@pytest.mark.asyncio
async def test_both_success_reports_both():
    with patch.object(od, "send_otp_email", AsyncMock()), \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=True)), \
         patch.object(od, "send_whatsapp_otp", AsyncMock()):
        res = await od.send_otp(phone=PHONE, code="1", channel="both", email="a@b.com")
    assert sorted(res.delivered) == ["email", "whatsapp"]
    assert res.masked_destinations(PHONE, "abc@b.com")["email"] == "a*****c@b.com"


@pytest.mark.asyncio
async def test_all_channels_fail_raises():
    with patch.object(od, "send_otp_email", AsyncMock(side_effect=_email_err())), \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=False)):
        with pytest.raises(od.OTPDeliveryError) as exc:
            await od.send_otp(phone=PHONE, code="1", channel="both", email="a@b.com")
    assert set(exc.value.failures) == {"email", "whatsapp"}


# --- 3. fallback ------------------------------------------------------------
@pytest.mark.asyncio
async def test_whatsapp_down_falls_back_to_email():
    with patch.object(od, "ensure_session_started", AsyncMock(return_value=False)), \
         patch.object(od, "send_otp_email", AsyncMock()) as em:
        res = await od.send_otp(phone=PHONE, code="1", channel="whatsapp", email="a@b.com")
    assert res.delivered == ["email"] and res.fallback_used
    em.assert_awaited_once()


@pytest.mark.asyncio
async def test_whatsapp_down_no_email_raises():
    with patch.object(od, "ensure_session_started", AsyncMock(return_value=False)):
        with pytest.raises(od.OTPDeliveryError):
            await od.send_otp(phone=PHONE, code="1", channel="whatsapp", email=None)


@pytest.mark.asyncio
async def test_email_down_falls_back_to_whatsapp():
    with patch.object(od, "send_otp_email", AsyncMock(side_effect=_email_err())), \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=True)), \
         patch.object(od, "send_whatsapp_otp", AsyncMock()) as wa:
        res = await od.send_otp(phone=PHONE, code="1", channel="email", email="a@b.com")
    assert res.delivered == ["whatsapp"] and res.fallback_used
    wa.assert_awaited_once()


@pytest.mark.asyncio
async def test_fallback_can_be_disabled():
    with patch.object(od, "send_otp_email", AsyncMock(side_effect=_email_err())), \
         patch.object(od, "send_whatsapp_otp", AsyncMock()) as wa:
        with pytest.raises(od.OTPDeliveryError):
            await od.send_otp(
                phone=PHONE, code="1", channel="email", email="a@b.com", allow_fallback=False
            )
    wa.assert_not_awaited()


# --- route-level: response fields, masking, cooldown release ----------------
USER = {"id": "u1", "email": "prosper@gmail.com", "tier": "free"}


class _Recorder(FakeSupabaseQuery):
    def __init__(self):
        super().__init__(data=[])
        self.deleted = 0

    def delete(self):
        self.deleted += 1
        return self


def test_route_reports_masked_destination_and_fallback(client, fake_supabase):
    fake_supabase.set_table("otp_codes", FakeSupabaseQuery(data=[]))
    with patch("app.api.v1.auth.lookup_user_auth_context", return_value=USER), \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=False)), \
         patch.object(od, "send_otp_email", AsyncMock()):
        resp = client.post(
            "/api/v1/auth/otp/request", json={"phone": PHONE, "channel": "whatsapp"}
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["delivered_channels"] == ["email"]
    assert body["fallback_used"] is True
    assert body["destinations"] == {"email": "p*****r@gmail.com"}
    assert "prosper@gmail.com" not in resp.text
    assert "p*****r@gmail.com" in body["message"]


def test_route_partial_both_succeeds(client, fake_supabase):
    fake_supabase.set_table("otp_codes", FakeSupabaseQuery(data=[]))
    with patch("app.api.v1.auth.lookup_user_auth_context", return_value=USER), \
         patch.object(od, "send_otp_email", AsyncMock(side_effect=_email_err())), \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=True)), \
         patch.object(od, "send_whatsapp_otp", AsyncMock()):
        resp = client.post(
            "/api/v1/auth/otp/request", json={"phone": PHONE, "channel": "both"}
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["delivered_channels"] == ["whatsapp"]
    assert PHONE not in resp.text
    assert body["destinations"]["whatsapp"] == "+260******003"


# --- 2. cooldown released on total failure ----------------------------------
def test_total_failure_deletes_otp_row_and_503(client, fake_supabase):
    rec = _Recorder()
    fake_supabase.set_table("otp_codes", rec)
    with patch("app.api.v1.auth.lookup_user_auth_context", return_value=USER), \
         patch.object(od, "send_otp_email", AsyncMock(side_effect=_email_err())), \
         patch.object(od, "ensure_session_started", AsyncMock(return_value=False)):
        resp = client.post(
            "/api/v1/auth/otp/request", json={"phone": PHONE, "channel": "both"}
        )
    assert resp.status_code == 503
    assert rec.deleted == 1


def test_success_keeps_otp_row(client, fake_supabase):
    rec = _Recorder()
    fake_supabase.set_table("otp_codes", rec)
    with patch("app.api.v1.auth.lookup_user_auth_context", return_value=USER), \
         patch.object(od, "send_otp_email", AsyncMock()):
        resp = client.post(
            "/api/v1/auth/otp/request", json={"phone": PHONE, "channel": "email"}
        )
    assert resp.status_code == 200
    assert rec.deleted == 0


# --- 4. brand rename --------------------------------------------------------
@pytest.mark.asyncio
async def test_otp_email_and_whatsapp_use_zedapply_brand(monkeypatch):
    from app.services import email as email_mod
    from app.services import whatsapp as wa_mod

    sent = {}
    monkeypatch.setattr(email_mod, "_api_ready", lambda: True)
    monkeypatch.setattr(email_mod.resend.Emails, "send", lambda p: sent.update(p))
    await email_mod.send_otp_email("a@b.com", "123456")
    assert sent["subject"] == "Your ZedApply verification code"
    assert "Zed CV" not in sent["html"] and "ZedApply" in sent["html"]

    with patch.object(wa_mod, "send_whatsapp_message", AsyncMock()) as m:
        await wa_mod.send_whatsapp_otp(PHONE, "123456")
    assert "ZedApply" in m.await_args.args[1] and "Zed CV" not in m.await_args.args[1]


def test_no_user_visible_zed_cv_in_email_or_whatsapp_sources():
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    for rel in ("services/email.py", "services/whatsapp.py"):
        text = (root / rel).read_text(encoding="utf-8")
        assert not re.search(r"Zed ?CV", text), rel


# --- 5. WAHA auto-restart ---------------------------------------------------
def _waha_client_factory(handler):
    real = httpx.AsyncClient

    def factory(*a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        return real(*a, **kw)

    return factory


@pytest.mark.asyncio
async def test_waha_failed_session_gets_one_restart(monkeypatch):
    from app.services import whatsapp as wa

    calls = []
    state = {"status": "FAILED"}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(200, json=[{"name": "default", "status": state["status"]}])
        if request.url.path.endswith("/restart"):
            state["status"] = "WORKING"
            return httpx.Response(201, json={})
        return httpx.Response(500)

    settings = MagicMock(waha_api_url="http://waha", waha_api_key="k")
    monkeypatch.setattr(wa, "get_settings", lambda: settings)
    monkeypatch.setattr(wa.httpx, "AsyncClient", _waha_client_factory(handler))
    monkeypatch.setattr(wa.asyncio, "sleep", AsyncMock())
    assert await wa.ensure_session_started("default", timeout_seconds=20) is True
    assert calls.count(("POST", "/api/sessions/default/restart")) == 1
    assert not any(p.endswith("/start") for _, p in calls)


@pytest.mark.asyncio
async def test_waha_working_session_is_not_restarted(monkeypatch):
    from app.services import whatsapp as wa

    calls = []

    def handler(request):
        calls.append(request.method)
        return httpx.Response(200, json=[{"name": "default", "status": "WORKING"}])

    settings = MagicMock(waha_api_url="http://waha", waha_api_key="k")
    monkeypatch.setattr(wa, "get_settings", lambda: settings)
    monkeypatch.setattr(wa.httpx, "AsyncClient", _waha_client_factory(handler))
    assert await wa.ensure_session_started("default", timeout_seconds=20) is True
    assert calls == ["GET"]


@pytest.mark.asyncio
async def test_waha_restart_does_not_recover_returns_false(monkeypatch):
    from app.services import whatsapp as wa

    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json=[{"name": "default", "status": "FAILED"}])
        return httpx.Response(201, json={})

    settings = MagicMock(waha_api_url="http://waha", waha_api_key="k")
    monkeypatch.setattr(wa, "get_settings", lambda: settings)
    monkeypatch.setattr(wa.httpx, "AsyncClient", _waha_client_factory(handler))
    monkeypatch.setattr(wa.asyncio, "sleep", AsyncMock())
    # Collapse the poll deadline so the loop ends immediately.
    assert await wa.ensure_session_started("default", timeout_seconds=0) is False


# --- 6. configurable defaults -----------------------------------------------
def test_default_channels_are_configurable(monkeypatch):
    from app.core import config

    monkeypatch.setenv("OTP_DEFAULT_CHANNEL_FREE", "whatsapp")
    monkeypatch.setenv("OTP_DEFAULT_CHANNEL_PAID", "both")
    config.get_settings.cache_clear()
    try:
        assert default_otp_channel_for_tier("free") == "whatsapp"
        assert default_otp_channel_for_tier("starter") == "both"
        monkeypatch.setenv("OTP_DEFAULT_CHANNEL_FREE", "carrier-pigeon")
        config.get_settings.cache_clear()
        assert default_otp_channel_for_tier("free") == "email"
    finally:
        monkeypatch.delenv("OTP_DEFAULT_CHANNEL_FREE")
        monkeypatch.delenv("OTP_DEFAULT_CHANNEL_PAID")
        config.get_settings.cache_clear()


def test_default_channels_ship_with_historical_values():
    assert default_otp_channel_for_tier("free") == "email"
    assert default_otp_channel_for_tier("professional") == "whatsapp"
