"""Tests for Supabase Oracle-NAT resilience helpers.

Covers:
- execute_with_retry retries transient connection drops (incl. the Oracle
  NAT "Server disconnected" RemoteProtocolError) and re-raises after
  exhausting attempts, but propagates non-transient errors immediately.
- disable_http2 forces the PostgREST session onto HTTP/1.1.
"""
from unittest.mock import patch

import httpx
import pytest

from app.lib.supabase_resilience import disable_http2, execute_with_retry


class TestExecuteWithRetry:
    def test_returns_on_first_success(self):
        calls = {"n": 0}

        def op():
            calls["n"] += 1
            return "ok"

        with patch("app.lib.supabase_resilience.time.sleep") as sleep:
            assert execute_with_retry(op) == "ok"
        assert calls["n"] == 1
        sleep.assert_not_called()

    def test_retries_then_succeeds_on_server_disconnected(self):
        calls = {"n": 0}

        def op():
            calls["n"] += 1
            if calls["n"] < 3:
                raise httpx.RemoteProtocolError("Server disconnected")
            return "recovered"

        with patch("app.lib.supabase_resilience.time.sleep") as sleep:
            assert execute_with_retry(op, attempts=3, base_delay=0.01) == "recovered"
        assert calls["n"] == 3
        # Slept between the two failed attempts (not after the success).
        assert sleep.call_count == 2

    def test_reraises_after_exhausting_attempts(self):
        calls = {"n": 0}

        def op():
            calls["n"] += 1
            raise httpx.ConnectError("connection reset by peer")

        with patch("app.lib.supabase_resilience.time.sleep"):
            with pytest.raises(httpx.ConnectError):
                execute_with_retry(op, attempts=3)
        assert calls["n"] == 3

    def test_does_not_retry_non_transient_error(self):
        calls = {"n": 0}

        def op():
            calls["n"] += 1
            raise ValueError("programming error")

        with patch("app.lib.supabase_resilience.time.sleep") as sleep:
            with pytest.raises(ValueError):
                execute_with_retry(op, attempts=3)
        # Non-transient errors propagate on the first attempt — no retry.
        assert calls["n"] == 1
        sleep.assert_not_called()

    def test_invalid_attempts_rejected(self):
        with pytest.raises(ValueError):
            execute_with_retry(lambda: "x", attempts=0)


class TestDisableHttp2:
    def test_postgrest_session_uses_http1(self):
        from supabase import create_client

        # create_client does not perform network I/O at construction; the
        # PostgREST session is built lazily on first access. The key must be
        # JWT-shaped (x.y.z) to pass supabase-py's format validation.
        client = create_client("https://fake.supabase.co", "aaaa.bbbb.cccc")
        assert client.postgrest.session._transport._pool._http2 is True

        disable_http2(client)
        assert client.postgrest.session._transport._pool._http2 is False

    def test_disable_http2_is_best_effort_on_bad_client(self):
        # A client object missing the expected internals must not raise —
        # we degrade to library defaults instead of breaking get_supabase().
        class Bogus:
            @property
            def postgrest(self):
                raise AttributeError("shape changed")

        bogus = Bogus()
        assert disable_http2(bogus) is bogus
