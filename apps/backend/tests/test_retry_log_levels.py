"""Exhausted-retry log levels: transient network errors must not page Sentry.

Sentry captures logging.ERROR+ as events. Retry exhaustion on flaky external
hosts (SSL EOF, ConnectError, ReadTimeout) is expected in a scraping pipeline
and every caller degrades gracefully — those log WARNING. Non-retryable
failures (auth errors, bugs) still log ERROR.
"""
import logging

import httpx
import pytest

import app.lib.retry as retry_mod
from app.lib.retry import async_call_with_llm_retry, call_with_llm_retry


@pytest.fixture(autouse=True)
def closed_circuit(monkeypatch):
    monkeypatch.setattr(retry_mod, "circuit_is_open", lambda: False)
    monkeypatch.setattr(retry_mod._circuit, "record_failure", lambda: None)
    monkeypatch.setattr(retry_mod._circuit, "record_success", lambda: None)
    # Keep the test fast: no sleeps between attempts.
    monkeypatch.setattr(retry_mod, "RETRY_WAIT_SECONDS", (0, 0, 0))


def _raise_connect_error():
    raise httpx.ConnectError("[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred")


def _raise_value_error():
    raise ValueError("schema mismatch — not retryable")


def test_transient_exhaustion_logs_warning(caplog):
    with caplog.at_level(logging.DEBUG, logger="app.lib.retry"):
        with pytest.raises(httpx.ConnectError):
            call_with_llm_retry(_raise_connect_error, log_prefix="embed")
    records = [r for r in caplog.records if "failed after retries" in r.message]
    assert records, "expected an exhaustion log"
    assert all(r.levelno == logging.WARNING for r in records)


def test_non_retryable_failure_logs_error(caplog):
    with caplog.at_level(logging.DEBUG, logger="app.lib.retry"):
        with pytest.raises(ValueError):
            call_with_llm_retry(_raise_value_error, log_prefix="embed")
    records = [r for r in caplog.records if "failed after retries" in r.message]
    assert records
    assert all(r.levelno == logging.ERROR for r in records)


@pytest.mark.asyncio
async def test_async_transient_exhaustion_logs_warning(caplog):
    async def _boom():
        raise httpx.ReadTimeout("timed out")

    with caplog.at_level(logging.DEBUG, logger="app.lib.retry"):
        with pytest.raises(httpx.ReadTimeout):
            await async_call_with_llm_retry(_boom, log_prefix="embed")
    records = [r for r in caplog.records if "failed after retries" in r.message]
    assert records
    assert all(r.levelno == logging.WARNING for r in records)
