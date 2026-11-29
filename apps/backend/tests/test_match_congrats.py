"""F6: WhatsApp congratulations composers + send/eligibility/idempotency."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from tests.conftest import FakeSupabase, FakeSupabaseQuery
from app.services import whatsapp
from app.services.match_congrats import (
    congrats_matches_from_rows,
    is_eligible_for_congrats,
    send_first_match_congrats,
)


def test_is_eligible_for_congrats():
    assert is_eligible_for_congrats(
        {"whatsapp_verified": True, "phone": "+260970000000"}
    )
    assert not is_eligible_for_congrats(
        {"whatsapp_verified": False, "phone": "+260970000000"}
    )
    assert not is_eligible_for_congrats({"whatsapp_verified": True, "phone": ""})


def test_congrats_matches_from_rows():
    rows = [
        {
            "id": "m1",
            "job_id": "j1",
            "score": 92,
            "matched_skills": ["python"],
            "jobs": {"title": "Backend Engineer", "company": "MTN", "location": "Lusaka"},
        }
    ]
    out = congrats_matches_from_rows(rows)
    assert out[0]["title"] == "Backend Engineer"
    assert out[0]["company"] == "MTN"
    assert out[0]["location"] == "Lusaka"
    assert out[0]["score"] == 92


@pytest.mark.asyncio
async def test_send_congrats_when_eligible_and_unsent():
    fake = FakeSupabase()
    fake.set_table("analytics_events", FakeSupabaseQuery(data=[]))
    matches = [
        {
            "title": "Backend Engineer",
            "company": "MTN",
            "location": "Lusaka",
            "score": 92,
            "matched_skills": ["python"],
        }
    ]
    with patch(
        "app.services.match_congrats.send_match_congrats", new_callable=AsyncMock
    ) as mock_send:
        sent = await send_first_match_congrats(
            "u1",
            matches,
            fake,
            user_row={
                "full_name": "Mwila Banda",
                "phone": "+260970000000",
                "whatsapp_verified": True,
            },
        )
    assert sent is True
    mock_send.assert_awaited_once()
    args = mock_send.await_args.args
    assert args[0] == "+260970000000"
    assert args[1] == "Mwila Banda"


@pytest.mark.asyncio
async def test_send_congrats_idempotent_when_already_sent():
    fake = FakeSupabase()
    fake.set_table("analytics_events", FakeSupabaseQuery(data=[{"id": "e1"}]))
    with patch(
        "app.services.match_congrats.send_match_congrats", new_callable=AsyncMock
    ) as mock_send:
        sent = await send_first_match_congrats(
            "u1",
            [{"title": "x"}],
            fake,
            user_row={"phone": "+260970000000", "whatsapp_verified": True},
        )
    assert sent is False
    mock_send.assert_not_awaited()


@pytest.mark.asyncio
async def test_send_congrats_skips_when_not_verified():
    fake = FakeSupabase()
    fake.set_table("analytics_events", FakeSupabaseQuery(data=[]))
    with patch(
        "app.services.match_congrats.send_match_congrats", new_callable=AsyncMock
    ) as mock_send:
        sent = await send_first_match_congrats(
            "u1",
            [{"title": "x"}],
            fake,
            user_row={"phone": "+260970000000", "whatsapp_verified": False},
        )
    assert sent is False
    mock_send.assert_not_awaited()


@pytest.mark.asyncio
async def test_send_congrats_force_bypasses_verification():
    fake = FakeSupabase()
    fake.set_table("analytics_events", FakeSupabaseQuery(data=[]))
    with patch(
        "app.services.match_congrats.send_match_congrats", new_callable=AsyncMock
    ) as mock_send:
        sent = await send_first_match_congrats(
            "u1",
            [{"title": "Analyst", "company": "ZANACO", "score": 90}],
            fake,
            user_row={"phone": "+260970000000", "whatsapp_verified": False},
            force=True,
        )
    assert sent is True
    mock_send.assert_awaited_once()


@pytest.mark.asyncio
async def test_send_congrats_empty_matches_noop():
    fake = FakeSupabase()
    with patch(
        "app.services.match_congrats.send_match_congrats", new_callable=AsyncMock
    ) as mock_send:
        sent = await send_first_match_congrats("u1", [], fake, user_row={})
    assert sent is False
    mock_send.assert_not_awaited()


@pytest.mark.asyncio
async def test_whatsapp_ack_and_congrats_text():
    with patch(
        "app.services.whatsapp.send_whatsapp_message", new_callable=AsyncMock
    ) as mock_msg:
        await whatsapp.send_cv_received_ack("+260970000000", "Mwila Banda")
        ack_text = mock_msg.await_args.args[1]
        assert "Mwila" in ack_text
        assert "CV" in ack_text

        await whatsapp.send_match_congrats(
            "+260970000000",
            "Mwila",
            [
                {
                    "title": "Backend Engineer",
                    "company": "MTN",
                    "location": "Lusaka",
                    "score": 92,
                    "matched_skills": ["python", "fastapi"],
                }
            ],
            "https://zedapply.com",
        )
        congrats_text = mock_msg.await_args.args[1]
        assert "matches are in" in congrats_text
        assert "Backend Engineer" in congrats_text
        assert "92% match" in congrats_text
        assert "https://zedapply.com/matches" in congrats_text
