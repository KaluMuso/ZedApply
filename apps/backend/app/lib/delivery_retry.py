"""Bounded retries for outbound delivery (WAHA, Resend) — separate from LLM retry."""
from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx
from tenacity import AsyncRetrying, Retrying, retry_if_exception, stop_after_attempt

logger = logging.getLogger(__name__)

T = TypeVar("T")

MAX_ATTEMPTS = 3
WAIT_SECONDS = (1, 3)


def is_retryable_delivery_error(exc: BaseException) -> bool:
    if isinstance(
        exc,
        (
            httpx.TimeoutException,
            httpx.NetworkError,
            httpx.ConnectError,
            httpx.ReadError,
            httpx.WriteError,
            ConnectionError,
            TimeoutError,
        ),
    ):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500
    msg = str(exc).lower()
    return "timeout" in msg or "temporarily unavailable" in msg or "503" in msg


def _wait_before_attempt(retry_state: object) -> float:
    attempt = getattr(retry_state, "attempt_number", 1)
    if attempt <= 1:
        return 0.0
    idx = min(attempt - 2, len(WAIT_SECONDS) - 1)
    return float(WAIT_SECONDS[idx])


def _retry_kwargs() -> dict[str, object]:
    return {
        "stop": stop_after_attempt(MAX_ATTEMPTS),
        "wait": _wait_before_attempt,
        "retry": retry_if_exception(is_retryable_delivery_error),
        "reraise": True,
    }


async def async_call_with_delivery_retry(
    fn: Callable[[], Awaitable[T]],
    *,
    log_prefix: str = "delivery",
) -> T:
    result: T | None = None
    try:
        async for attempt in AsyncRetrying(**_retry_kwargs()):
            with attempt:
                result = await fn()
    except Exception as exc:
        logger.error("%s failed after %s attempts: %s", log_prefix, MAX_ATTEMPTS, exc)
        raise
    assert result is not None
    return result


def call_with_delivery_retry(
    fn: Callable[[], T],
    *,
    log_prefix: str = "delivery",
) -> T:
    result: T | None = None
    try:
        for attempt in Retrying(**_retry_kwargs(), sleep=time.sleep):
            with attempt:
                result = fn()
    except Exception as exc:
        logger.error("%s failed after %s attempts: %s", log_prefix, MAX_ATTEMPTS, exc)
        raise
    assert result is not None
    return result
