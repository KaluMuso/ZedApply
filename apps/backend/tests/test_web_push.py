"""Web Push service and subscribe route tests."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.services.web_push import (
    HIGH_MATCH_PUSH_THRESHOLD,
    build_high_match_payload,
    vapid_configured,
)


class TestWebPushHelpers:
    def test_build_high_match_payload_compact(self):
        payload = build_high_match_payload(
            match_id="m-1",
            job_title="Software Engineer",
            score=92.4,
            app_url="https://zedapply.com",
        )
        assert payload["score"] == 92
        assert payload["url"] == "/matches/m-1"
        assert "Software Engineer" in payload["title"]
        raw = str(payload)
        assert len(raw) < 512

    def test_vapid_configured_requires_both_keys(self, monkeypatch):
        monkeypatch.setenv("VAPID_PRIVATE_KEY", "priv")
        monkeypatch.setenv("VAPID_PUBLIC_KEY", "pub")
        from app.core.config import get_settings

        get_settings.cache_clear()
        settings = get_settings()
        assert vapid_configured(settings) is True


class TestPushSubscribeRoute:
    def test_subscribe_stores_subscription(self, client: TestClient, auth_headers):
        with patch("app.api.v1.push.vapid_configured", return_value=True):
            with patch(
                "app.api.v1.push.upsert_subscription",
                new=AsyncMock(),
            ) as upsert:
                res = client.post(
                    "/api/v1/push/subscribe",
                    headers=auth_headers,
                    json={
                        "endpoint": "https://push.example/sub/abc",
                        "keys": {"p256dh": "key", "auth": "secret"},
                    },
                )
        assert res.status_code == 200
        assert res.json()["ok"] is True
        upsert.assert_awaited_once()


class TestHighMatchNotify:
    def test_notify_skips_below_threshold(self):
        from app.services.notifications import notify_high_match_web_pushes

        supabase = MagicMock()
        supabase.table.return_value.select.return_value.eq.return_value.in_.return_value.gte.return_value.not_.is_.return_value.execute.return_value = MagicMock(
            data=[]
        )
        sent = asyncio.run(
            notify_high_match_web_pushes("u1", ["j1"], supabase, min_score=HIGH_MATCH_PUSH_THRESHOLD)
        )
        assert sent == 0

    def test_notify_sends_for_high_scores(self):
        from app.services.notifications import notify_high_match_web_pushes

        supabase = MagicMock()
        supabase.table.return_value.select.return_value.eq.return_value.in_.return_value.gte.return_value.not_.is_.return_value.execute.return_value = MagicMock(
            data=[
                {
                    "id": "match-1",
                    "job_id": "j1",
                    "score": 90,
                    "jobs": {"title": "Analyst"},
                }
            ]
        )
        with patch(
            "app.services.notifications.send_high_match_push",
            new=AsyncMock(return_value=1),
        ) as send_push:
            sent = asyncio.run(
                notify_high_match_web_pushes("u1", ["j1"], supabase)
            )
        assert sent == 1
        send_push.assert_awaited_once()

    def test_notify_only_queries_passed_job_ids(self):
        from app.services.notifications import notify_high_match_web_pushes

        supabase = MagicMock()
        in_mock = supabase.table.return_value.select.return_value.eq.return_value.in_
        in_mock.return_value.gte.return_value.not_.is_.return_value.execute.return_value = MagicMock(
            data=[]
        )
        asyncio.run(notify_high_match_web_pushes("u1", ["j-new"], supabase))
        in_mock.assert_called_with("job_id", ["j-new"])


class TestStaleSubscriptionCleanup:
    """404/410 from the push service must delete the subscription."""

    @staticmethod
    def _failing_response(status: int):
        import requests

        resp = requests.Response()
        resp.status_code = status
        # requests.Response is falsy for 4xx/5xx -- the original bug.
        assert not resp
        return resp

    def _run(self, status: int):
        from pywebpush import WebPushException

        from app.services import web_push

        exc = WebPushException("gone", response=self._failing_response(status))
        sub = {"id": "s1", "endpoint": "https://push.example/e1", "p256dh": "k", "auth_secret": "a"}
        settings = MagicMock(vapid_private_key="p", vapid_public_key="q", vapid_claims_email="a@b.c")
        with patch.object(web_push, "list_user_subscriptions", new=AsyncMock(return_value=[sub])), \
             patch.object(web_push, "send_web_push", side_effect=exc), \
             patch.object(web_push, "delete_subscription_by_endpoint", new=AsyncMock()) as delete:
            result = asyncio.run(
                web_push.deliver_payload_to_user("u1", {"title": "x"}, MagicMock(), settings=settings)
            )
        return result, delete

    def test_410_deletes_subscription(self):
        result, delete = self._run(410)
        delete.assert_awaited_once()
        assert (result.sent, result.stale_removed, result.failed) == (0, 1, 0)

    def test_404_deletes_subscription(self):
        result, delete = self._run(404)
        delete.assert_awaited_once()
        assert result.stale_removed == 1

    def test_other_errors_keep_subscription_and_record_reason(self):
        result, delete = self._run(403)
        delete.assert_not_awaited()
        assert result.failed == 1
        assert result.errors == ["push_service_403"]
