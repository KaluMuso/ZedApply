"""Engagement polls: option validation, fuzzed scheduling, due-send."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import channel_polls as cp
from app.services.channel_polls import (
    PollValidationError,
    compute_poll_slots,
    normalize_options,
)

_NOW = datetime(2026, 7, 9, 4, 0, tzinfo=timezone.utc)  # 06:00 CAT


def test_normalize_options_dedups_and_bounds():
    assert normalize_options([" Yes ", "yes", "No", ""]) == ["Yes", "No"]
    with pytest.raises(PollValidationError):
        normalize_options(["only one"])
    with pytest.raises(PollValidationError):
        normalize_options([f"opt{i}" for i in range(13)])  # >12


def test_compute_slots_are_in_window_future_and_spread():
    rng = random.Random(42)
    slots = compute_poll_slots(
        6, over_days=3, now=_NOW,
        window_start_hour=7, window_end_hour=21, tz_offset_hours=2, rng=rng,
    )
    assert len(slots) == 6
    assert slots == sorted(slots)
    for s in slots:
        assert s > _NOW  # never scheduled in the past
        local_hour = (s + timedelta(hours=2)).hour
        assert 7 <= local_hour < 21  # inside the daytime posting window
    # 6 polls over 3 days must touch more than one calendar day.
    assert len({(s + timedelta(hours=2)).date() for s in slots}) >= 2


def test_compute_slots_deterministic_for_seed():
    a = compute_poll_slots(4, over_days=2, now=_NOW, window_start_hour=7,
                           window_end_hour=21, tz_offset_hours=2, rng=random.Random(7))
    b = compute_poll_slots(4, over_days=2, now=_NOW, window_start_hour=7,
                           window_end_hour=21, tz_offset_hours=2, rng=random.Random(7))
    assert a == b


def test_schedule_polls_inserts_rows():
    supabase = MagicMock()
    inserted = MagicMock()
    inserted.data = [{"id": "p1"}, {"id": "p2"}]
    supabase.table.return_value.insert.return_value.execute.return_value = inserted
    settings = MagicMock(
        channel_post_window_start_hour=7,
        channel_post_window_end_hour=21,
        channel_post_tz_offset_hours=2,
    )
    with patch.object(cp, "get_settings", return_value=settings):
        rows = cp.schedule_polls(
            supabase,
            [
                {"question": "Best sector?", "options": ["Mining", "ICT", "Health"]},
                {"question": "Remote ok?", "options": ["Yes", "No"], "multiple_answers": True},
            ],
            over_days=4,
            now=_NOW,
            rng=random.Random(1),
        )
    assert len(rows) == 2
    payload = supabase.table.return_value.insert.call_args[0][0]
    assert payload[0]["status"] == "scheduled"
    assert "scheduled_for" in payload[0]
    assert payload[1]["multiple_answers"] is True


@pytest.mark.asyncio
async def test_send_due_polls_disabled_channel_noops():
    settings = MagicMock(
        whatsapp_channel_publish_enabled=False, whatsapp_publish_channel_id="123@newsletter"
    )
    with patch.object(cp, "get_settings", return_value=settings):
        result = await cp.send_due_polls(MagicMock(), now=_NOW)
    assert result["reason"] == "channel_disabled"


@pytest.mark.asyncio
async def test_send_due_polls_sends_and_marks():
    settings = MagicMock(
        whatsapp_channel_publish_enabled=True, whatsapp_publish_channel_id="123@newsletter"
    )
    supabase = MagicMock()
    due = MagicMock()
    due.data = [{"id": "p1", "question": "Q?", "options": ["A", "B"], "multiple_answers": False}]
    (
        supabase.table.return_value.select.return_value.eq.return_value
        .lte.return_value.order.return_value.limit.return_value.execute.return_value
    ) = due
    with patch.object(cp, "get_settings", return_value=settings), patch.object(
        cp, "waha_send_poll", new_callable=AsyncMock, return_value={"id": "wamid.X"}
    ) as mock_send:
        result = await cp.send_due_polls(supabase, now=_NOW)
    assert result == {"sent": 1, "failed": 0}
    mock_send.assert_awaited_once()
    assert mock_send.await_args.kwargs["chat_id"] == "123@newsletter"


@pytest.mark.asyncio
async def test_send_due_polls_marks_failed_on_waha_error():
    settings = MagicMock(
        whatsapp_channel_publish_enabled=True, whatsapp_publish_channel_id="123@newsletter"
    )
    supabase = MagicMock()
    due = MagicMock()
    due.data = [{"id": "p1", "question": "Q?", "options": ["A", "B"]}]
    (
        supabase.table.return_value.select.return_value.eq.return_value
        .lte.return_value.order.return_value.limit.return_value.execute.return_value
    ) = due
    with patch.object(cp, "get_settings", return_value=settings), patch.object(
        cp, "waha_send_poll", new_callable=AsyncMock, side_effect=RuntimeError("waha down")
    ):
        result = await cp.send_due_polls(supabase, now=_NOW)
    assert result == {"sent": 0, "failed": 1}
