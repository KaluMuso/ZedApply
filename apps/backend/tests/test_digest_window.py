"""Fuzzed digest send window: deterministic per-user slots in [07:00, 09:00) CAT."""
from datetime import datetime, timezone

from app.services.daily_digest import _digest_slot_reached

# tz_offset=2 (CAT). Window 07:00-09:00 CAT == 05:00-07:00 UTC.
_W = {"start_hour": 7, "end_hour": 9, "tz_offset": 2}


def _utc(h, m=0):
    return datetime(2026, 7, 10, h, m, tzinfo=timezone.utc)


def test_before_window_no_one_is_ready():
    # 04:00 UTC == 06:00 CAT, before the 07:00 window opens.
    assert not _digest_slot_reached("user-abc", _utc(4), **_W)
    assert not _digest_slot_reached("user-xyz", _utc(4), **_W)


def test_after_window_everyone_is_ready():
    # 08:00 UTC == 10:00 CAT, past the 09:00 close — catch-up for all.
    assert _digest_slot_reached("user-abc", _utc(8), **_W)
    assert _digest_slot_reached("user-xyz", _utc(8), **_W)


def test_mid_window_spreads_users():
    # 06:00 UTC == 08:00 CAT, one hour into the two-hour window: roughly half
    # of a large user set should have their slot reached, the rest not yet.
    now = _utc(6)
    reached = sum(
        _digest_slot_reached(f"user-{i}", now, **_W) for i in range(200)
    )
    assert 0 < reached < 200  # genuinely spread, not all-or-nothing


def test_slot_is_deterministic_per_user_and_day():
    now = _utc(6, 5)
    a = _digest_slot_reached("stable-user", now, **_W)
    b = _digest_slot_reached("stable-user", now, **_W)
    assert a == b


def test_disabled_window_is_always_ready():
    # start >= end disables the spread.
    assert _digest_slot_reached("u", _utc(4), start_hour=9, end_hour=9, tz_offset=2)
