"""Channel-post pacing: WhatsApp slot reservation + FB/IG skip-gate."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from app.services import channel_pacing as cp


class _Q:
    def __init__(self, data):
        self._data = data
        self.in_calls = []
        self.eq_calls = []

    def select(self, *a, **k):
        return self

    def eq(self, *a, **k):
        self.eq_calls.append(a)
        return self

    def in_(self, *a, **k):
        self.in_calls.append(a)
        return self

    def gte(self, *a, **k):
        return self

    def order(self, *a, **k):
        return self

    def execute(self):
        res = MagicMock()
        res.data = self._data
        return res


def _sb(data):
    s = MagicMock()
    s.table.return_value = _Q(data)
    return s


def test_reserve_slot_empty_returns_now():
    before = datetime.now(timezone.utc)
    slot = cp.reserve_channel_slot(_sb([]), gap_minutes=20, daily_cap=12)
    after = datetime.now(timezone.utc)
    assert slot is not None
    assert before - timedelta(seconds=1) <= slot <= after + timedelta(seconds=1)


def test_reserve_slot_staggers_gap_after_last():
    now = datetime.now(timezone.utc)
    last = now + timedelta(minutes=5)  # a post already scheduled ahead
    slot = cp.reserve_channel_slot(
        _sb([{"next_attempt_at": last.isoformat()}]),
        gap_minutes=20,
        daily_cap=12,
        jitter_minutes=0,
    )
    assert slot == last + timedelta(minutes=20)


def test_reserve_slot_jitter_stays_within_range():
    now = datetime.now(timezone.utc)
    last = now + timedelta(minutes=5)
    for _ in range(10):
        slot = cp.reserve_channel_slot(
            _sb([{"next_attempt_at": last.isoformat()}]),
            gap_minutes=20,
            daily_cap=12,
            jitter_minutes=10,
        )
        assert last + timedelta(minutes=20) <= slot <= last + timedelta(minutes=30)


def test_reserve_slot_clamps_to_now_when_last_is_old():
    now = datetime.now(timezone.utc)
    old = now - timedelta(hours=2)  # old + 20min still in the past
    slot = cp.reserve_channel_slot(
        _sb([{"next_attempt_at": old.isoformat()}]), gap_minutes=20, daily_cap=12
    )
    assert slot >= now - timedelta(seconds=1)
    assert slot <= now + timedelta(seconds=1)


def test_reserve_slot_counts_only_deliverable_statuses():
    """Failed/dead-lettered rows must not eat the daily cap (July 6 incident:
    13k dead letters made the cap read as exhausted and blocked all posts)."""
    supabase = _sb([])
    q = supabase.table.return_value
    cp.reserve_channel_slot(supabase, gap_minutes=20, daily_cap=12)
    assert q.in_calls, "expected a status filter on the cap query"
    col, values = q.in_calls[0]
    assert col == "status"
    assert set(values) == {"pending", "processing", "sent"}


def test_reserve_slot_daily_cap_returns_none():
    rows = [{"next_attempt_at": datetime.now(timezone.utc).isoformat()}] * 12
    assert cp.reserve_channel_slot(_sb(rows), gap_minutes=20, daily_cap=12) is None


def test_reserve_slot_query_failure_falls_back_to_now():
    s = MagicMock()
    s.table.side_effect = RuntimeError("db down")
    slot = cp.reserve_channel_slot(s, gap_minutes=20, daily_cap=12)
    assert slot is not None  # fail-open: never blocks a post


def test_social_gate_open_when_empty():
    assert cp.social_gate_ok(_sb([]), gap_minutes=20, daily_cap=12) is True


def test_social_gate_blocks_when_recent():
    recent = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    assert cp.social_gate_ok(_sb([{"published_at": recent}]), gap_minutes=20, daily_cap=12) is False


def test_social_gate_open_when_last_is_old():
    old = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()
    assert cp.social_gate_ok(_sb([{"published_at": old}]), gap_minutes=20, daily_cap=12) is True


def test_social_gate_blocks_at_daily_cap():
    old = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()
    rows = [{"published_at": old}] * 12
    assert cp.social_gate_ok(_sb(rows), gap_minutes=20, daily_cap=12) is False


def test_social_gate_fails_open_on_error():
    s = MagicMock()
    s.table.side_effect = RuntimeError("db down")
    assert cp.social_gate_ok(s, gap_minutes=20, daily_cap=12) is True


def test_social_gate_counts_attempts_not_only_successes():
    """A failing integration must self-throttle. If the gate only counted
    successful posts, every failed post would let the next cron re-attempt,
    hammering the Graph API into a Meta spam block (code 368 — what happened
    on 2026-07-06). So the query must NOT filter by success."""
    sb = _sb([])
    cp.social_gate_ok(sb, gap_minutes=20, daily_cap=12)
    q = sb.table.return_value
    for call in q.eq_calls:
        assert "success" not in call, "social gate must count attempts, not just successes"


# --- daytime posting window (CAT, UTC+2) -----------------------------------

# clamp_to_window() takes start_hour/end_hour; the gate functions take the
# window_-prefixed variants.
_CAT_CLAMP = dict(start_hour=7, end_hour=21, tz_offset_hours=2)
_CAT_GATE = dict(window_start_hour=7, window_end_hour=21, tz_offset_hours=2)


def test_clamp_before_window_jumps_to_todays_open():
    # 00:20 UTC == 02:20 CAT (before 07:00 CAT) -> 07:00 CAT == 05:00 UTC.
    when = datetime(2026, 7, 8, 0, 20, tzinfo=timezone.utc)
    out = cp.clamp_to_window(when, **_CAT_CLAMP)
    assert out == datetime(2026, 7, 8, 5, 0, tzinfo=timezone.utc)


def test_clamp_inside_window_unchanged():
    # 12:00 UTC == 14:00 CAT, inside [07:00, 21:00) -> unchanged.
    when = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    assert cp.clamp_to_window(when, **_CAT_CLAMP) == when


def test_clamp_after_window_jumps_to_next_day_open():
    # 20:00 UTC == 22:00 CAT (>= 21:00) -> next day 07:00 CAT == 05:00 UTC.
    when = datetime(2026, 7, 8, 20, 0, tzinfo=timezone.utc)
    out = cp.clamp_to_window(when, **_CAT_CLAMP)
    assert out == datetime(2026, 7, 9, 5, 0, tzinfo=timezone.utc)


def test_clamp_disabled_when_start_ge_end():
    when = datetime(2026, 7, 8, 3, 0, tzinfo=timezone.utc)
    assert cp.clamp_to_window(when, start_hour=0, end_hour=0, tz_offset_hours=2) == when


def test_reserve_slot_overnight_batch_lands_at_window_open(monkeypatch):
    """An empty-queue post enqueued at 02:20 CAT schedules for 07:00 CAT."""
    fixed = datetime(2026, 7, 8, 0, 20, tzinfo=timezone.utc)  # 02:20 CAT
    monkeypatch.setattr(cp, "_utcnow", lambda: fixed)
    slot = cp.reserve_channel_slot(
        _sb([]), gap_minutes=20, daily_cap=12, jitter_minutes=0, **_CAT_GATE
    )
    assert slot == datetime(2026, 7, 8, 5, 0, tzinfo=timezone.utc)  # 07:00 CAT


def test_reserve_slot_daytime_unaffected_by_window(monkeypatch):
    fixed = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)  # 14:00 CAT
    monkeypatch.setattr(cp, "_utcnow", lambda: fixed)
    slot = cp.reserve_channel_slot(
        _sb([]), gap_minutes=20, daily_cap=12, jitter_minutes=0, **_CAT_GATE
    )
    assert slot == fixed


def test_social_gate_blocked_outside_window(monkeypatch):
    fixed = datetime(2026, 7, 8, 0, 20, tzinfo=timezone.utc)  # 02:20 CAT
    monkeypatch.setattr(cp, "_utcnow", lambda: fixed)
    # Even with an empty log (would otherwise be allowed), the window blocks it.
    assert cp.social_gate_ok(_sb([]), gap_minutes=20, daily_cap=12, **_CAT_GATE) is False


def test_social_gate_allowed_inside_window(monkeypatch):
    fixed = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)  # 14:00 CAT
    monkeypatch.setattr(cp, "_utcnow", lambda: fixed)
    assert cp.social_gate_ok(_sb([]), gap_minutes=20, daily_cap=12, **_CAT_GATE) is True
