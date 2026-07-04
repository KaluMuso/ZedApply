"""Regression tests for notification-queue recovery + delivery correctness.

Covers two audit findings:
  * stale 'processing' rows are re-claimable (were silently lost forever)
  * a bookkeeping error AFTER a successful send never re-classifies the send
    as a failure (which would re-send / false dead-letter the message)
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.notification_queue import processor as proc
from app.services.notification_queue.constants import STATUS_FAILED, STATUS_PROCESSING
from tests.conftest import FakeSupabaseQuery


class _QB:
    """Chainable query-builder stub that answers by which filters were used."""

    def __init__(self, store):
        self.store = store
        self.filters = {}
        self._update = None

    def select(self, *a, **k):
        return self

    def update(self, patch):
        self._update = patch
        return self

    def in_(self, col, vals):
        self.filters[("in", col)] = vals
        return self

    def eq(self, col, val):
        self.filters[("eq", col)] = val
        return self

    def lte(self, col, val):
        return self

    def lt(self, col, val):
        return self

    def order(self, *a, **k):
        return self

    def limit(self, n):
        return self

    def execute(self):
        res = MagicMock()
        if self._update is not None:
            self.store["updates"].append((self._update, self.filters.get(("in", "id"))))
            res.data = []
            return res
        if ("in", "status") in self.filters:
            res.data = self.store["pending"]
        elif self.filters.get(("eq", "status")) == STATUS_PROCESSING:
            res.data = self.store["stale"]
        else:
            res.data = []
        return res


@pytest.mark.asyncio
async def test_stale_processing_reset_to_failed_and_dispatched():
    store = {"pending": [], "stale": [{"id": "stuck-1"}], "updates": []}
    supabase = MagicMock()
    supabase.table.side_effect = lambda name: _QB(store)

    with patch.object(
        proc, "dispatch_queue_item", new_callable=AsyncMock, return_value={"status": "sent"}
    ) as mock_dispatch:
        counts = await proc.process_pending_notifications(supabase, limit=50)

    # The stuck row was flipped back to FAILED (so the claim path can re-send).
    resets = [u for u in store["updates"] if u[0].get("status") == STATUS_FAILED]
    assert resets, "stale processing row was not reset to failed"
    assert resets[0][1] == ["stuck-1"]
    mock_dispatch.assert_awaited()
    assert any(c.args[1] == "stuck-1" for c in mock_dispatch.await_args_list)
    assert counts["sent"] == 1


@pytest.mark.asyncio
@patch("app.services.notification_queue.processor.waha_send_text", new_callable=AsyncMock)
@patch(
    "app.services.whatsapp.ensure_session_started",
    new_callable=AsyncMock,
    return_value=True,
)
@patch("app.services.notification_queue.processor._record_receipt", new_callable=AsyncMock)
async def test_post_send_bookkeeping_error_stays_sent(
    mock_receipt, _session, mock_send, fake_supabase
):
    # Send succeeds; the receipt write then blows up. Must NOT reschedule.
    mock_send.return_value = {"id": "waha-1"}
    mock_receipt.side_effect = RuntimeError("db write failed")
    row = {
        "id": "q-1",
        "status": "pending",
        "destination": "260761359005@c.us",
        "body": "hi",
        "channel": "whatsapp_1to1",
        "message_type": "test",
        "attempt_count": 0,
        "max_attempts": 7,
        "user_id": None,
        "metadata": {},
    }
    fake_supabase.set_table("notification_queue", FakeSupabaseQuery(data=[row]))
    fake_supabase.set_table("notification_attempts", FakeSupabaseQuery(data=[]))
    fake_supabase.set_table("notification_receipts", FakeSupabaseQuery(data=[]))

    result = await proc.dispatch_queue_item(fake_supabase, "q-1")

    assert result["status"] == "sent"  # not retry_scheduled / dead_letter
    mock_send.assert_awaited_once()  # sent exactly once, no re-send
