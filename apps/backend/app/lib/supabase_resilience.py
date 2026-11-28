"""Resilience helpers for Supabase (PostgREST over httpx) on the Oracle VM.

Two related mitigations for the Oracle Cloud NAT "silent idle drop" that
manifests as ``RemoteProtocolError: Server disconnected`` mid-request when
the backend talks to Supabase (Sentry ZEDCV-BACKEND-2C, culprit
``/api/v1/profile``):

1. :func:`disable_http2` — ``postgrest`` (and gotrue/storage) hardcode
   ``http2=True``. HTTP/2 multiplexes every REST call over a single
   long-lived TCP connection, so once the NAT gateway silently drops that
   idle connection the next request reusing it dies with
   "Server disconnected". Forcing HTTP/1.1 makes httpx use a fresh
   connection per request, which is resilient to the silent drop.

2. :func:`execute_with_retry` — a thin retry wrapper for idempotent
   Supabase reads. Even with HTTP/1.1, a connection can still die in the
   narrow window between send and first byte; one transparent retry turns
   that into a success instead of a user-facing 503.
"""
from __future__ import annotations

import logging
import time
from typing import Callable, TypeVar

import httpx

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Transport-level errors that indicate a dropped/!established connection
# rather than an application error. These are safe to retry on idempotent
# reads. RemoteProtocolError ("Server disconnected") is the Oracle NAT
# symptom specifically. We deliberately do NOT retry postgrest APIError
# (4xx/5xx with a real HTTP response) here — those are not connection drops.
_TRANSIENT_SUPABASE_ERRORS: tuple[type[BaseException], ...] = (
    httpx.RemoteProtocolError,
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.ReadError,
    httpx.ReadTimeout,
    httpx.WriteError,
    httpx.PoolTimeout,
    httpx.NetworkError,
)


def disable_http2(client, keepalive_seconds: float = 15.0):
    """Rebuild the Supabase PostgREST session to speak HTTP/1.1.

    Best-effort: if the supabase/postgrest internals change shape we log
    and return the client unmodified rather than break client creation
    (a degraded-but-working client beats no client).
    """
    try:
        postgrest = client.postgrest  # lazy-inits the postgrest sub-client
        old_session = postgrest.session
        # Reuse the same session class (postgrest.utils.SyncClient, an
        # httpx.Client subclass) so behaviour (e.g. its aclose alias) is
        # preserved. Carry over base_url/headers/timeout from the original.
        new_session = type(old_session)(
            base_url=old_session.base_url,
            headers=old_session.headers,
            timeout=client.options.postgrest_client_timeout,
            verify=True,
            follow_redirects=True,
            http2=False,
            # Short keep-alive: reuse warm connections across requests but
            # close them before the Oracle NAT silently drops idle flows.
            limits=httpx.Limits(
                max_connections=50,
                max_keepalive_connections=20,
                keepalive_expiry=keepalive_seconds,
            ),
        )
        old_session.close()
        postgrest.session = new_session
    except Exception:  # pragma: no cover - defensive against lib changes
        logger.warning(
            "Could not force HTTP/1.1 on Supabase PostgREST session; "
            "continuing with library defaults.",
            exc_info=True,
        )
    return client


def execute_with_retry(
    build_and_execute: Callable[[], T],
    *,
    attempts: int = 3,
    base_delay: float = 0.3,
) -> T:
    """Run an idempotent Supabase query, retrying transient connection drops.

    ``build_and_execute`` MUST be a zero-arg callable that *builds the query
    and calls* ``.execute()`` each time it is invoked, e.g.::

        execute_with_retry(
            lambda: sb.table("users").select("*").eq("id", uid).execute()
        )

    It has to rebuild on each attempt because an httpx request is
    single-shot: once a connection drops mid-flight the in-progress request
    cannot be replayed.

    Only retries transport-level disconnects (see
    ``_TRANSIENT_SUPABASE_ERRORS``). Application errors (postgrest APIError,
    programming errors) propagate immediately on the first attempt.
    """
    if attempts < 1:
        raise ValueError("attempts must be >= 1")

    last_exc: BaseException | None = None
    for attempt in range(1, attempts + 1):
        try:
            return build_and_execute()
        except _TRANSIENT_SUPABASE_ERRORS as exc:
            last_exc = exc
            if attempt >= attempts:
                break
            logger.warning(
                "Transient Supabase connection error (attempt %d/%d): %s",
                attempt,
                attempts,
                exc,
            )
            time.sleep(base_delay * attempt)

    assert last_exc is not None  # loop only exits here after catching
    raise last_exc
