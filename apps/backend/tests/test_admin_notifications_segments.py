"""Segmented broadcast targeting: schema validation + users-query filters."""
from unittest.mock import MagicMock

import pytest

from app.schemas.admin_notifications import (
    AdminNotificationCreate,
    NotificationTargetAudience,
)
from app.services.admin_notifications import _apply_audience_filter


def _base(**kw):
    return {"title": "Hi", "body": "There", **kw}


def test_segment_audiences_require_segment_value():
    for aud in ("location", "activity", "alert_frequency"):
        with pytest.raises(ValueError):
            AdminNotificationCreate(**_base(target_audience=aud))
    # With a value they validate.
    AdminNotificationCreate(**_base(target_audience="location", segment_value="Lusaka"))


def test_tier_and_all_reject_segment_value():
    with pytest.raises(ValueError):
        AdminNotificationCreate(**_base(target_audience="all", segment_value="Lusaka"))
    with pytest.raises(ValueError):
        AdminNotificationCreate(**_base(target_audience="tier", target_tier="free", segment_value="x"))
    with pytest.raises(ValueError):
        AdminNotificationCreate(**_base(target_audience="tier"))  # tier needs target_tier


def _q():
    q = MagicMock()
    for m in ("eq", "ilike", "gte", "or_"):
        getattr(q, m).return_value = q
    return q


def test_location_filter_uses_ilike():
    q = _q()
    _apply_audience_filter(
        q, target_audience=NotificationTargetAudience.location,
        target_tier=None, segment_value="Copperbelt",
    )
    q.ilike.assert_called_once_with("location", "%Copperbelt%")


def test_alert_frequency_filter_uses_eq():
    q = _q()
    _apply_audience_filter(
        q, target_audience=NotificationTargetAudience.alert_frequency,
        target_tier=None, segment_value="weekly",
    )
    q.eq.assert_called_once_with("alert_frequency", "weekly")


def test_activity_active_vs_dormant():
    active = _q()
    _apply_audience_filter(
        active, target_audience=NotificationTargetAudience.activity,
        target_tier=None, segment_value="active",
    )
    active.gte.assert_called_once()
    assert active.gte.call_args[0][0] == "last_active_at"

    dormant = _q()
    _apply_audience_filter(
        dormant, target_audience=NotificationTargetAudience.activity,
        target_tier=None, segment_value="dormant",
    )
    dormant.or_.assert_called_once()
    assert "last_active_at.is.null" in dormant.or_.call_args[0][0]


def test_all_audience_applies_no_filter():
    q = _q()
    out = _apply_audience_filter(
        q, target_audience=NotificationTargetAudience.all,
        target_tier=None, segment_value=None,
    )
    assert out is q
    q.eq.assert_not_called()
    q.ilike.assert_not_called()
