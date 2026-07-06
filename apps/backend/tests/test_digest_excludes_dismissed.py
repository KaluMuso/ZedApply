"""Digest queries must exclude dismissed matches (2026-07-06 audit F6).

A user who dismissed a match must never be re-notified about that job via
WhatsApp/email digests. The fakes in conftest don't apply filters, so these
tests spy on the query chain and assert the status filter is actually sent.
"""
from datetime import datetime, timezone

import pytest

from app.api.v1.matches import _send_due_digest
from app.services.matching import _MATCH_ACTIVE_STATUSES

from tests.conftest import FakeSupabase, FakeSupabaseQuery


class SpyQuery(FakeSupabaseQuery):
    def __init__(self, data=None, count=None):
        super().__init__(data=data, count=count)
        self.in_calls: list[tuple] = []

    def in_(self, *a, **kw):
        self.in_calls.append(a)
        return self


@pytest.mark.asyncio
async def test_send_due_digest_filters_out_dismissed_matches():
    supabase = FakeSupabase()
    matches_query = SpyQuery(data=[])
    supabase.set_table("matches", matches_query)

    user = {
        "id": "user-1",
        "alert_frequency": "daily",
        "last_notification_at": None,
    }
    sent = await _send_due_digest(user, supabase, datetime.now(timezone.utc))

    assert sent is False  # no matches -> nothing sent
    assert ("status", list(_MATCH_ACTIVE_STATUSES)) in matches_query.in_calls, (
        "digest match query must filter status to active statuses so "
        "dismissed matches are never re-surfaced"
    )
    assert "dismissed" not in _MATCH_ACTIVE_STATUSES
