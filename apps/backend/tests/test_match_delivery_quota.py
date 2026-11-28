"""Tier delivery quota: only credited matches appear in feeds."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.services.matching import (
    backfill_match_credits,
    fetch_delivered_match_rows,
    match_rpc_limit_for_user,
)
from tests.test_track4b import MemorySupabase


@pytest.mark.asyncio
async def test_match_rpc_limit_respects_remaining_quota():
    with (
        patch(
            "app.services.matching.check_match_quota",
            new_callable=AsyncMock,
            return_value=(True, 7),
        ),
        patch(
            "app.services.matching.get_user_tier_limit",
            new_callable=AsyncMock,
            return_value=("free", 7, True),
        ),
    ):
        limit = await match_rpc_limit_for_user("u1", object(), 50)
    assert limit == 7


@pytest.mark.asyncio
async def test_match_rpc_limit_zero_when_no_remaining():
    with (
        patch(
            "app.services.matching.check_match_quota",
            new_callable=AsyncMock,
            return_value=(False, 0),
        ),
        patch(
            "app.services.matching.get_user_tier_limit",
            new_callable=AsyncMock,
            return_value=("free", 3, True),
        ),
    ):
        limit = await match_rpc_limit_for_user("u1", object(), 50)
    assert limit == 0


@pytest.mark.asyncio
async def test_fetch_delivered_keeps_prior_month_credits_while_job_open():
    """A match credited in a previous month stays visible while its job is
    still open — the month window only governs quota, not display."""
    supabase = MemorySupabase(
        {
            "matches": [
                {
                    "id": "m-old",
                    "user_id": "u1",
                    "job_id": "j-old",
                    "score": 90,
                    "status": "new",
                    "matched_skills": ["python", "sql", "excel"],
                    "credited_at": "2026-06-23T20:36:59+00:00",
                    "jobs": {"id": "j-old", "title": "June role", "is_active": True},
                },
                {
                    "id": "m-new",
                    "user_id": "u1",
                    "job_id": "j-new",
                    "score": 80,
                    "status": "new",
                    "matched_skills": ["python", "sql", "excel"],
                    "credited_at": "2026-07-02T22:00:27+00:00",
                    "jobs": {"id": "j-new", "title": "July role", "is_active": True},
                },
            ],
            "subscriptions": [{"user_id": "u1", "tier": "super_standard", "status": "active"}],
        }
    )
    rows = await fetch_delivered_match_rows("u1", supabase, min_score=50, limit=50)
    assert {r["job_id"] for r in rows} == {"j-old", "j-new"}


@pytest.mark.asyncio
async def test_fetch_delivered_excludes_matches_for_archived_jobs():
    supabase = MemorySupabase(
        {
            "matches": [
                {
                    "id": "m-open",
                    "user_id": "u1",
                    "job_id": "j-open",
                    "score": 90,
                    "status": "new",
                    "matched_skills": ["python", "sql", "excel"],
                    "credited_at": "2026-06-01T00:00:00+00:00",
                    "jobs": {"id": "j-open", "title": "Open", "is_active": True},
                },
                {
                    "id": "m-closed",
                    "user_id": "u1",
                    "job_id": "j-closed",
                    "score": 95,
                    "status": "new",
                    "matched_skills": ["python", "sql", "excel"],
                    "credited_at": "2026-06-01T00:00:00+00:00",
                    "jobs": {
                        "id": "j-closed",
                        "title": "Long closed",
                        "is_active": False,
                        "closing_date": "2026-01-31",
                    },
                },
            ],
            "subscriptions": [],
        }
    )
    rows = await fetch_delivered_match_rows("u1", supabase, min_score=50, limit=50)
    assert {r["job_id"] for r in rows} == {"j-open"}

    rows_with_archived = await fetch_delivered_match_rows(
        "u1", supabase, min_score=50, limit=50, include_archived=True
    )
    assert {r["job_id"] for r in rows_with_archived} == {"j-open", "j-closed"}


@pytest.mark.asyncio
async def test_fetch_delivered_excludes_uncredited_rows():
    now = datetime.now(timezone.utc)
    supabase = MemorySupabase(
        {
            "matches": [
                {
                    "id": "m1",
                    "user_id": "u1",
                    "job_id": "j1",
                    "score": 90,
                    "status": "new",
                    "matched_skills": ["python", "sql", "excel"],
                    "credited_at": now.isoformat(),
                    "jobs": {"id": "j1", "title": "A", "is_active": True},
                },
                {
                    "id": "m2",
                    "user_id": "u1",
                    "job_id": "j2",
                    "score": 85,
                    "status": "new",
                    "matched_skills": ["python", "sql", "excel"],
                    "credited_at": None,
                    "jobs": {"id": "j2", "title": "B", "is_active": True},
                },
            ],
            "subscriptions": [{"user_id": "u1", "tier": "free", "status": "active"}],
        }
    )
    rows = await fetch_delivered_match_rows("u1", supabase, min_score=50, limit=50)
    job_ids = {r["job_id"] for r in rows}
    assert job_ids == {"j1"}


@pytest.mark.asyncio
async def test_backfill_credits_via_credit_matches_for_cycle():
    now = datetime.now(timezone.utc)
    supabase = MemorySupabase(
        {
            "matches": [
                {
                    "id": "m2",
                    "user_id": "u1",
                    "job_id": "high",
                    "score": 95,
                    "status": "new",
                    "matched_skills": ["python", "sql", "excel"],
                    "credited_at": None,
                },
            ],
            "subscriptions": [],
            "users": [{"id": "u1", "subscription_tier": "free"}],
        }
    )
    with (
        patch(
            "app.services.matching.check_match_quota",
            new_callable=AsyncMock,
            return_value=(True, 1),
        ),
        patch(
            "app.services.matching.credit_matches_for_cycle",
            new_callable=AsyncMock,
            return_value=["high"],
        ) as mock_credit,
    ):
        credited = await backfill_match_credits("u1", supabase)
    assert credited == ["high"]
    mock_credit.assert_called_once()
