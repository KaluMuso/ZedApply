"""_subscription_row_active must not report expired paid plans as active."""
from datetime import datetime, timedelta, timezone

from app.api.v1.subscription import _subscription_row_active


def _iso(delta_days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=delta_days)).isoformat()


def test_expired_paid_plan_inactive():
    assert not _subscription_row_active(
        {"status": "active", "tier": "super_standard", "current_period_end": _iso(-30)}
    )


def test_current_paid_plan_active():
    assert _subscription_row_active(
        {"status": "active", "tier": "professional", "current_period_end": _iso(5)}
    )


def test_free_without_end_active():
    assert _subscription_row_active({"status": "active", "tier": "free", "current_period_end": None})


def test_cancelled_inactive():
    assert not _subscription_row_active({"status": "cancelled", "tier": "professional"})
