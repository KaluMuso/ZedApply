"""Stage 5 reliability: atomic credit RPC, delivery retry, LLM fail-closed, migrations."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from app.core.config import get_settings
from app.core.tier_gating import effective_subscription_tier
from app.lib.delivery_retry import (
    async_call_with_delivery_retry,
    call_with_delivery_retry,
    is_retryable_delivery_error,
)
from app.services.llm_budget import LLMDailyCapExceeded, assert_llm_daily_budget
from app.services.notification_delivery import record_notification_failure
from tests.conftest import FakeSupabase, FakeSupabaseQuery

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "supabase" / "migrations"


@pytest.fixture
def budget_supabase(fake_supabase):
    fake_supabase.set_table(
        "llm_usage_log",
        FakeSupabaseQuery(
            data=[
                {
                    "prompt_tokens": 500_000,
                    "completion_tokens": 100_000,
                    "cost_usd": 1.25,
                }
            ]
        ),
    )
    return fake_supabase


def _read(name: str) -> str:
    return (MIGRATIONS / name).read_text(encoding="utf-8")


def test_146_credit_matches_rpc_defined():
    sql = _read("146_credit_matches_atomic.sql")
    assert "credit_matches_for_cycle" in sql
    assert "FOR UPDATE OF m2 SKIP LOCKED" in sql
    assert "GRANT EXECUTE" in sql


def test_147_notification_failures_table():
    sql = _read("147_notification_failures.sql")
    assert "notification_failures" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql


def test_153_notification_queue_tables():
    sql = _read("153_notification_queue.sql")
    for name in (
        "notification_queue",
        "notification_attempts",
        "notification_receipts",
        "notification_dead_letters",
        "waha_health_snapshots",
    ):
        assert name in sql


def test_148_downgrade_subs_pgcron_guarded():
    sql = _read("148_downgrade_subs_pgcron.sql")
    assert "pg_extension WHERE extname = 'pg_cron'" in sql
    assert "downgrade_expired_subscriptions" in sql
    assert "0 3 * * *" in sql


def test_is_retryable_delivery_error_http_503():
    response = httpx.Response(503, request=httpx.Request("POST", "https://example.com"))
    err = httpx.HTTPStatusError("fail", request=response.request, response=response)
    assert is_retryable_delivery_error(err) is True


@pytest.mark.asyncio
async def test_async_delivery_retry_succeeds_after_transient_failure():
    calls = {"n": 0}

    async def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 2:
            raise httpx.ConnectError("reset")
        return "ok"

    assert await async_call_with_delivery_retry(flaky, log_prefix="test") == "ok"
    assert calls["n"] == 2


def test_sync_delivery_retry_raises_after_max_attempts():
    def always_fail() -> None:
        response = httpx.Response(502, request=httpx.Request("POST", "https://x"))
        raise httpx.HTTPStatusError("bad", request=response.request, response=response)

    with pytest.raises(httpx.HTTPStatusError):
        call_with_delivery_retry(always_fail, log_prefix="test")


def test_llm_budget_fail_closed_when_rollup_fails(monkeypatch, budget_supabase):
    monkeypatch.setenv("LLM_DAILY_SPEND_CAP_USD", "5.0")
    monkeypatch.setenv("LLM_DAILY_TOKEN_CAP", "0")
    get_settings.cache_clear()

    class _BrokenQuery(FakeSupabaseQuery):
        def gte(self, *_a, **_kw):
            raise RuntimeError("db down")

    budget_supabase.set_table("llm_usage_log", _BrokenQuery())

    with pytest.raises(LLMDailyCapExceeded, match="could not be verified"):
        assert_llm_daily_budget(budget_supabase)


def test_effective_subscription_tier_downgrades_when_expired():
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    row = {"subscription_tier": "professional", "subscription_expires_at": past}
    assert effective_subscription_tier(row) == "free"


def test_effective_subscription_tier_keeps_paid_when_active():
    future = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    row = {"subscription_tier": "starter", "subscription_expires_at": future}
    assert effective_subscription_tier(row) == "starter"


def test_record_notification_failure_inserts_row():
    captured: list[dict] = []

    class _CaptureQuery(FakeSupabaseQuery):
        def insert(self, row):
            captured.append(row)
            return self

    client = FakeSupabase()
    client.set_table("notification_failures", _CaptureQuery())
    record_notification_failure(
        client,
        channel="whatsapp_daily_digest",
        user_id="user-1",
        destination="+260970000000",
        error_message="timeout",
    )
    assert captured[0]["channel"] == "whatsapp_daily_digest"
    assert captured[0]["user_id"] == "user-1"
