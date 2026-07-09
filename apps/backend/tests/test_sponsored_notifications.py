"""Sponsored notifications: validation, disclosure payload, skills targeting."""
from unittest.mock import MagicMock

import pytest

from app.schemas.admin_notifications import AdminNotificationCreate
from app.services.admin_notifications import _build_push_payload, _users_with_skills


def _base(**kw):
    return {"title": "Hi", "body": "There", "target_audience": "all", **kw}


def test_sponsored_requires_advertiser_and_http_click_url():
    with pytest.raises(ValueError):
        AdminNotificationCreate(**_base(is_sponsored=True))  # no advertiser/click
    with pytest.raises(ValueError):
        AdminNotificationCreate(
            **_base(is_sponsored=True, advertiser_name="Acme", click_url="not-a-url")
        )
    # Valid sponsored ad.
    AdminNotificationCreate(
        **_base(
            is_sponsored=True,
            advertiser_name="Acme Bank",
            click_url="https://acme.example/promo",
        )
    )


def test_push_payload_sponsored_discloses_and_routes_through_tracker():
    payload = _build_push_payload(
        {
            "id": "c1",
            "title": "0% loans this month",
            "body": "Apply today.",
            "is_sponsored": True,
            "advertiser_name": "Acme Bank",
            "advertiser_logo_url": "https://cdn/acme.png",
            "click_url": "https://acme.example/promo",
        }
    )
    assert payload["body"].startswith("Sponsored · Acme Bank")
    assert payload["icon"] == "https://cdn/acme.png"
    # Click routes through the tracker (counts + 302), not straight to the ad.
    assert payload["url"].endswith("/api/v1/notifications/ad/c1")
    assert payload["data"]["sponsored"] is True


def test_push_payload_non_sponsored_unchanged():
    payload = _build_push_payload({"id": "c2", "title": "T", "body": "B", "url": "matches"})
    assert payload["url"] == "/matches"
    assert payload["icon"] == "/icons/icon-192.svg"
    assert payload["data"]["sponsored"] is False


def test_users_with_skills_intersects_skill_and_user_tables():
    supabase = MagicMock()
    skills_res = MagicMock(); skills_res.data = [{"id": "s1"}, {"id": "s2"}]
    us_res = MagicMock(); us_res.data = [{"user_id": "u1"}, {"user_id": "u2"}]
    # skills lookup then user_skills lookup, in order.
    supabase.table.return_value.select.return_value.in_.return_value.execute.side_effect = [
        skills_res,
        us_res,
    ]
    out = _users_with_skills(supabase, ["Welding", "welding", "  "])  # dedup + blanks
    assert out == {"u1", "u2"}


def test_users_with_skills_none_when_empty():
    assert _users_with_skills(MagicMock(), []) is None
    assert _users_with_skills(MagicMock(), ["  "]) is None
