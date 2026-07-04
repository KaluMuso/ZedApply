"""WAHA health loop auto-recovery: restart reachable-but-stopped sessions."""
from unittest.mock import AsyncMock, patch

import pytest

import app.services.notification_queue.health_monitor as hm
from tests.test_track4b import MemorySupabase


@pytest.fixture(autouse=True)
def reset_recovery_cooldown():
    hm._last_recovery_attempt_at = None
    yield
    hm._last_recovery_attempt_at = None


def _supabase():
    return MemorySupabase({"waha_health_snapshots": []})


def _no_alerts():
    return (
        patch.object(hm, "_send_admin_email_alert", new_callable=AsyncMock),
        patch.object(hm, "_send_admin_whatsapp_alert", new_callable=AsyncMock),
        patch.object(hm, "_send_admin_push_alert", new_callable=AsyncMock),
    )


class TestWahaAutoRecovery:
    @pytest.mark.asyncio
    async def test_stopped_session_restarts_and_skips_alert(self):
        email, wa, push = _no_alerts()
        fetches = [
            (True, "STOPPED", [{"status": "STOPPED"}]),
            (True, "WORKING", [{"status": "WORKING"}]),
        ]
        with (
            patch.object(
                hm, "_fetch_sessions", new_callable=AsyncMock, side_effect=fetches
            ),
            patch(
                "app.services.whatsapp.ensure_session_started",
                new_callable=AsyncMock,
                return_value=True,
            ) as mock_start,
            email as mock_email,
            wa,
            push,
        ):
            result = await hm.run_waha_health_check(_supabase())

        mock_start.assert_awaited_once()
        assert result["is_healthy"] is True
        assert result["recovery"] == "auto_restarted"
        assert result["alert_sent"] is False
        mock_email.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_failed_restart_alerts_with_note(self):
        email, wa, push = _no_alerts()
        with (
            patch.object(
                hm,
                "_fetch_sessions",
                new_callable=AsyncMock,
                return_value=(True, "STOPPED", [{"status": "STOPPED"}]),
            ),
            patch(
                "app.services.whatsapp.ensure_session_started",
                new_callable=AsyncMock,
                return_value=False,
            ),
            email as mock_email,
            wa,
            push,
        ):
            result = await hm.run_waha_health_check(_supabase())

        assert result["is_healthy"] is False
        assert result["recovery"] == "auto_restart_failed"
        assert result["alert_sent"] is True
        msg = mock_email.await_args.args[1]
        assert "Automatic session restart was attempted and failed" in msg

    @pytest.mark.asyncio
    async def test_second_check_within_cooldown_skips_restart(self):
        email, wa, push = _no_alerts()
        with (
            patch.object(
                hm,
                "_fetch_sessions",
                new_callable=AsyncMock,
                return_value=(True, "STOPPED", [{"status": "STOPPED"}]),
            ),
            patch(
                "app.services.whatsapp.ensure_session_started",
                new_callable=AsyncMock,
                return_value=False,
            ) as mock_start,
            email,
            wa,
            push,
        ):
            supabase = _supabase()
            await hm.run_waha_health_check(supabase)
            result2 = await hm.run_waha_health_check(supabase)

        mock_start.assert_awaited_once()  # not twice
        assert result2["recovery"] is None

    @pytest.mark.asyncio
    async def test_unreachable_never_attempts_restart(self):
        email, wa, push = _no_alerts()
        with (
            patch.object(
                hm,
                "_fetch_sessions",
                new_callable=AsyncMock,
                return_value=(False, "unreachable", []),
            ),
            patch(
                "app.services.whatsapp.ensure_session_started",
                new_callable=AsyncMock,
            ) as mock_start,
            email as mock_email,
            wa,
            push,
        ):
            result = await hm.run_waha_health_check(_supabase())

        mock_start.assert_not_awaited()
        assert result["is_healthy"] is False
        assert result["recovery"] is None
        assert result["alert_sent"] is True
        mock_email.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_healthy_session_never_attempts_restart(self):
        email, wa, push = _no_alerts()
        with (
            patch.object(
                hm,
                "_fetch_sessions",
                new_callable=AsyncMock,
                return_value=(True, "WORKING", [{"status": "WORKING"}]),
            ),
            patch(
                "app.services.whatsapp.ensure_session_started",
                new_callable=AsyncMock,
            ) as mock_start,
            email,
            wa,
            push,
        ):
            result = await hm.run_waha_health_check(_supabase())

        mock_start.assert_not_awaited()
        assert result["is_healthy"] is True
        assert result["alert_sent"] is False
