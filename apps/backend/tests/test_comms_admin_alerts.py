"""Health/admin alert throttling (one per incident + one recovery) and misc."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

import app.services.notification_queue.health_monitor as hm
from tests.test_track4b import MemorySupabase

N8N = Path(__file__).resolve().parents[3] / "infra" / "n8n"


def _sb():
    return MemorySupabase({"waha_health_snapshots": []})


@pytest.mark.asyncio
async def test_outage_alerts_once_then_recovery_once():
    sb = _sb()
    down = (True, "STOPPED", [{"status": "STOPPED"}])
    up = (True, "WORKING", [{"status": "WORKING"}])
    with patch.object(hm, "_fetch_sessions", new=AsyncMock(side_effect=[down] * 12 + [up, up])), \
         patch("app.services.whatsapp.ensure_session_started", new=AsyncMock(return_value=False)), \
         patch.object(hm, "_recovery_allowed", return_value=False), \
         patch.object(hm, "_send_admin_email_alert", new=AsyncMock()) as email, \
         patch.object(hm, "_send_admin_push_alert", new=AsyncMock()) as push, \
         patch.object(hm, "_send_admin_whatsapp_alert", new=AsyncMock()) as wa, \
         patch("app.services.notification_queue.session_gate.send_session_recovered_email") as rec:
        results = [await hm.run_waha_health_check(sb) for _ in range(12)]   # 1h of 5-min checks
        assert [r["alert_sent"] for r in results].count(True) == 1
        email.assert_awaited_once()
        push.assert_awaited_once()
        wa.assert_not_awaited()          # never WhatsApp-alert while WhatsApp is down
        first = await hm.run_waha_health_check(sb)
        second = await hm.run_waha_health_check(sb)
    assert first["recovered_notice"] is True and second["recovered_notice"] is False
    rec.assert_called_once()
    wa.assert_awaited_once()             # single recovery message
    assert email.await_count == 1


@pytest.mark.asyncio
async def test_queue_deferral_alert_shares_the_incident_state():
    from app.core.config import get_settings
    from app.services.notification_queue import session_gate as gate

    sb = _sb()
    cfg = get_settings()
    with patch.object(gate, "send_session_down_email", return_value=True) as mail:
        assert await gate.alert_session_down_once(sb, cfg, "down") is True
        for _ in range(50):                      # every deferred queue item calls this
            assert await gate.alert_session_down_once(sb, cfg, "down") is False
    mail.assert_called_once()
    assert gate.close_incident(sb) is True and gate.close_incident(sb) is False


def test_ops_alert_bucket_is_six_hours():
    from app.api.v1.admin_ops import _hour_bucket_key

    with patch("app.api.v1.admin_ops.datetime") as dt:
        from datetime import datetime, timezone

        dt.now.return_value = datetime(2026, 11, 29, 14, 40, tzinfo=timezone.utc)
        assert _hour_bucket_key("wf").endswith("2026-11-29T12")


def test_daily_digest_workflow_ticks_every_15_min_across_the_window():
    d = json.loads((N8N / "daily_digest_dual_channel.json").read_text(encoding="utf-8"))
    triggers = {n["name"]: n["parameters"]["rule"]["interval"][0]["expression"]
                for n in d["nodes"] if n["type"].endswith("scheduleTrigger")}
    assert "0 7 * * *" in triggers.values()          # email: once a day
    assert "*/15 7-9 * * *" in triggers.values()     # WhatsApp: every 15 min
    assert d["settings"]["timezone"] == "Africa/Lusaka"
    urls = {n["name"]: n["parameters"]["url"] for n in d["nodes"] if "url" in n["parameters"]}
    wa_trigger = next(k for k, v in triggers.items() if v.startswith("*/15"))
    assert d["connections"][wa_trigger]["main"][0][0]["node"] == "Load cron env (WhatsApp)"
    assert d["connections"]["Load cron env (WhatsApp)"]["main"][0][0]["node"] == "Send WhatsApp Digests"
    assert urls["Send Email Digests"].endswith("trigger-daily-digest-email")


def test_legacy_digest_workflow_is_marked_deprecated():
    d = json.loads((N8N / "notification_digest_every_24h.json").read_text(encoding="utf-8"))
    assert d["active"] is False and "DEPRECATED" in d["meta"]["description"]


def test_digest_slots_catch_up_after_window_so_every_user_is_sent():
    from datetime import datetime, timezone
    from app.services.daily_digest import _digest_slot_reached

    late = datetime(2026, 11, 29, 7, 45, tzinfo=timezone.utc)  # 09:45 Lusaka
    assert all(_digest_slot_reached(f"u{i}", late, start_hour=7, end_hour=9, tz_offset=2)
               for i in range(200))


def test_restore_script_plan_keeps_explicit_opt_outs_off():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "restore_email", Path(__file__).resolve().parents[1] / "scripts" / "restore_email_notifications.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    users = [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d", "alert_frequency": "muted"}, {"id": "e"}]
    consent = [
        {"user_id": "b", "consent_type": "marketing_email", "granted": False, "granted_at": "2026-05-02"},
        {"user_id": "c", "consent_type": "marketing_email", "granted": False, "granted_at": "2026-05-01"},
        {"user_id": "c", "consent_type": "marketing_email", "granted": True, "granted_at": "2026-05-03"},
        {"user_id": "a", "consent_type": "marketing_whatsapp", "granted": False, "granted_at": "2026-05-01"},
    ]
    restore, kept = mod.plan_restore(users, consent)
    assert restore == ["a", "c", "e"]            # c re-subscribed later; a only opted out of WhatsApp
    assert kept == {"consent_log_opt_out": ["b"], "alert_frequency_muted": ["d"]}
    assert mod.plan_restore(users, consent, include_muted=True)[0] == ["a", "c", "d", "e"]
