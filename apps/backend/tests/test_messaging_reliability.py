"""Messaging reliability: idempotent dead-lettering, WAHA session gate,
non-blocking/throttled admin alerts, WAHA 422 body capture, ops endpoint."""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.core.config import Settings
from app.services import admin_alerts
from app.services.notification_queue import delivery_state as ds
from app.services.notification_queue import processor as proc
from app.services.notification_queue import session_gate as gate
from app.services.notification_queue.waha_client import waha_send_text


class Recorder:
    """Table-aware stub: records writes, returns canned rows per table."""

    def __init__(self, tables=None, insert_error=None):
        self.tables = tables or {}
        self.writes = []
        self.insert_error = insert_error

    def table(self, name):
        return _Q(self, name)


class _Q:
    def __init__(self, rec, name):
        self.rec, self.name, self._op, self._payload = rec, name, "select", None

    def __getattr__(self, attr):
        if attr in ("insert", "update", "upsert"):
            def _w(payload, *a, **k):
                self._op, self._payload = attr, payload
                return self
            return _w
        return lambda *a, **k: self

    def execute(self):
        res = MagicMock()
        if self._op != "select":
            self.rec.writes.append((self.name, self._op, self._payload))
            if self._op == "insert" and self.rec.insert_error:
                raise self.rec.insert_error
            base = (self.rec.tables.get(self.name) or [{}])[0]
            res.data = [{**base, **self._payload}] if isinstance(self._payload, dict) else []
            return res
        res.data = self.rec.tables.get(self.name, [])
        res.count = len(res.data)
        return res


def _row(**kw):
    base = {
        "id": "q-1", "status": "pending", "destination": "260@c.us", "body": "hi",
        "channel": "whatsapp_admin", "message_type": "admin_alert",
        "attempt_count": 0, "max_attempts": 7, "user_id": None, "metadata": {},
    }
    base.update(kw)
    return base


@pytest.fixture(autouse=True)
def _reset_gate():
    gate.invalidate_session_cache()
    yield
    gate.invalidate_session_cache()


# --- a. idempotent dead letter -------------------------------------------
@pytest.mark.asyncio
async def test_dead_letter_skips_insert_when_already_present():
    rec = Recorder({"notification_dead_letters": [{"queue_id": "q-1"}]})
    with patch.object(ds, "record_notification_failure") as fail:
        await ds._move_to_dead_letter(rec, _row(attempt_count=7), "boom")
    assert not [w for w in rec.writes if w[0] == "notification_dead_letters"]
    assert any(w[0] == "notification_queue" and w[2]["status"] == "dead_letter" for w in rec.writes)
    fail.assert_not_called()


@pytest.mark.asyncio
async def test_dead_letter_swallows_duplicate_key_race():
    rec = Recorder(insert_error=Exception(
        'duplicate key value violates unique constraint "notification_dead_letters_queue_id_key"'))
    with patch.object(ds, "record_notification_failure") as fail:
        await ds._move_to_dead_letter(rec, _row(attempt_count=7), "boom")  # no raise
    fail.assert_not_called()


@pytest.mark.asyncio
async def test_exhausted_row_is_finished_not_resent():
    rec = Recorder({"notification_queue": [_row(status="failed", attempt_count=7)],
                    "notification_dead_letters": [{"queue_id": "q-1"}]})
    with patch.object(proc, "waha_send_text", new_callable=AsyncMock) as send:
        out = await proc.dispatch_queue_item(rec, "q-1")
    assert out["status"] == "dead_letter"
    send.assert_not_called()


# --- b. session gate -----------------------------------------------------
@pytest.mark.asyncio
async def test_session_down_defers_without_burning_attempt_and_alerts_once():
    rec = Recorder({"notification_queue": [_row()]})
    with patch("app.services.whatsapp.ensure_session_started", new_callable=AsyncMock, return_value=False), \
         patch.object(gate, "fetch_session_status", new_callable=AsyncMock,
                      return_value={"status": "SCAN_QR_CODE"}), \
         patch.object(ds, "alert_session_down_once", new_callable=AsyncMock) as alert, \
         patch.object(proc, "waha_send_text", new_callable=AsyncMock) as send:
        out = await proc.dispatch_queue_item(rec, "q-1")
    assert out["status"] == "waha_unavailable"
    assert "SCAN_QR_CODE" in out["error"]
    send.assert_not_called()
    assert not [w for w in rec.writes if w[0] == "notification_attempts"]
    upd = [w[2] for w in rec.writes if w[0] == "notification_queue"][-1]
    assert upd["status"] == "failed" and "attempt_count" not in upd
    alert.assert_awaited_once()


@pytest.mark.asyncio
async def test_gate_caches_down_state():
    with patch("app.services.whatsapp.ensure_session_started", new_callable=AsyncMock,
               return_value=False) as ens, \
         patch.object(gate, "fetch_session_status", new_callable=AsyncMock,
                      return_value={"status": "STOPPED"}):
        await gate.check_session_ready()
        ok, _ = await gate.check_session_ready()
    assert ok is False
    assert ens.await_count == 1


@pytest.mark.asyncio
async def test_waha_422_session_body_is_deferred_not_dead_lettered():
    req = httpx.Request("POST", "http://waha:3000/api/sendText")
    resp = httpx.Response(422, request=req, text='{"message":"Session status is not as expected. status: SCAN_QR_CODE"}')
    exc = httpx.HTTPStatusError("Client error '422' | WAHA body: " + resp.text, request=req, response=resp)
    rec = Recorder({"notification_queue": [_row()]})
    with patch("app.services.whatsapp.ensure_session_started", new_callable=AsyncMock, return_value=True), \
         patch.object(proc, "waha_send_text", new_callable=AsyncMock, side_effect=exc), \
         patch.object(ds, "alert_session_down_once", new_callable=AsyncMock):
        out = await proc.dispatch_queue_item(rec, "q-1")
    assert out["status"] == "waha_unavailable"
    assert not [w for w in rec.writes if w[0] == "notification_dead_letters"]


@pytest.mark.asyncio
async def test_alert_session_down_throttled():
    cfg = Settings(supabase_url="x", supabase_key="x", gemini_api_key="x", jwt_secret="x",
                   resend_api_key="re_x", contact_email="ops@example.test")
    recent = datetime.now(timezone.utc).isoformat()
    sup = Recorder({"ai_cache": [{"id": "1", "result": {"last_alert_at": recent}}]})
    with patch("app.services.email.send_admin_email") as send:
        assert await gate.alert_session_down_once(sup, cfg, "down") is False
    send.assert_not_called()
    old = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
    sup = Recorder({"ai_cache": [{"id": "1", "result": {"last_alert_at": old}}]})
    with patch("app.services.email.send_admin_email", return_value=True) as send:
        assert await gate.alert_session_down_once(sup, cfg, "down") is True
    send.assert_called_once()


@pytest.mark.asyncio
async def test_wait_for_delivery_does_not_spin_on_unavailable():
    rec = Recorder({"notification_queue": [_row()]})
    with patch.object(proc, "dispatch_queue_item", new_callable=AsyncMock,
                      return_value={"status": "waha_unavailable", "error": "not WORKING"}) as d:
        with pytest.raises(RuntimeError, match="not WORKING"):
            await proc.wait_for_queue_delivery(rec, "q-1", timeout_seconds=5)
    assert d.await_count == 1


# --- c. review-queue alert is non-blocking and throttled -----------------
@pytest.mark.asyncio
async def test_review_alert_enqueues_without_waiting():
    cfg = Settings(supabase_url="x", supabase_key="x", gemini_api_key="x", jwt_secret="x",
                   enable_admin_whatsapp_alerts=True, waha_api_url="http://waha:3000")
    rec = Recorder({"jobs": [], "ai_cache": []})
    with patch.object(admin_alerts, "count_review_required_jobs", new_callable=AsyncMock, return_value=771), \
         patch.object(admin_alerts, "enqueue_notification", new_callable=AsyncMock, return_value="q-9"), \
         patch.object(admin_alerts, "get_supabase", return_value=rec), \
         patch.object(admin_alerts, "dispatch_queue_item", new_callable=AsyncMock), \
         patch("app.services.notification_queue.processor.wait_for_queue_delivery",
               new_callable=AsyncMock) as wait:
        out = await admin_alerts.check_review_queue_and_alert(rec, cfg)
    assert out["alerted"] is True
    wait.assert_not_called()


def test_review_alert_throttle_rules():
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(hours=2)).isoformat()
    assert admin_alerts._throttled(recent, 771, 780) is True
    assert admin_alerts._throttled(recent, 100, 400) is False  # material change
    assert admin_alerts._throttled((now - timedelta(hours=30)).isoformat(), 771, 771) is False
    assert admin_alerts._throttled(None, None, 50) is False


# --- WAHA 422 body is preserved ------------------------------------------
@pytest.mark.asyncio
async def test_waha_send_text_error_includes_body():
    cfg = Settings(supabase_url="x", supabase_key="x", gemini_api_key="x", jwt_secret="x",
                   waha_api_url="http://waha:3000", waha_api_key="k")
    transport = httpx.MockTransport(lambda r: httpx.Response(422, text='{"message":"bad chatId"}'))
    real = httpx.AsyncClient
    with patch("app.services.notification_queue.waha_client.httpx.AsyncClient",
               lambda **kw: real(transport=transport, **kw)):
        with pytest.raises(httpx.HTTPStatusError) as ei:
            await waha_send_text(chat_id="1@c.us", text="x", settings=cfg)
    assert "bad chatId" in str(ei.value)
    assert ei.value.response.status_code == 422


# --- d. configurable from address ----------------------------------------
def test_admin_email_uses_configured_from():
    from app.services import email as email_mod
    s = MagicMock(admin_alert_from_email="Ops <ops@example.test>", resend_from_email="Zed <a@b.test>")
    with patch.object(email_mod, "get_settings", return_value=s), \
         patch.object(email_mod, "_send", return_value=True) as sent:
        email_mod.send_admin_email("to@x.test", "s", "h")
    assert sent.call_args.kwargs["from_email"] == "Ops <ops@example.test>"
    s.admin_alert_from_email = ""
    with patch.object(email_mod, "get_settings", return_value=s), \
         patch.object(email_mod, "_send", return_value=True) as sent:
        email_mod.send_admin_email("to@x.test", "s", "h")
    assert sent.call_args.kwargs["from_email"] == "Zed <a@b.test>"


# --- e. ops endpoint ------------------------------------------------------
def test_session_endpoint(client, fake_supabase):
    with patch("app.api.v1.admin_whatsapp.fetch_session_status", new_callable=AsyncMock,
               return_value={"session_name": "default", "reachable": True,
                             "status": "SCAN_QR_CODE", "working": False, "engine": "WEBJS"}):
        r = client.get("/api/v1/admin/whatsapp/session", headers={"INGEST_API_KEY": "test-ingest-key"})
    assert r.status_code == 200
    assert r.json()["status"] == "SCAN_QR_CODE"
    assert r.json()["working"] is False
