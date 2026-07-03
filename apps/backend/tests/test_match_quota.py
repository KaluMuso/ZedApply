"""Match list / refresh quota fields and refresh_computing flag."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.schemas.tier_config import UNLIMITED_MATCHES
from app.services.match_quota import (
    assert_match_delivery_quota,
    build_match_quota_snapshot,
)


class TestBuildMatchQuotaSnapshot:
    @patch(
        "app.services.match_quota.check_match_quota",
        new_callable=AsyncMock,
        return_value=(True, 36),
    )
    @patch(
        "app.services.match_quota.get_user_tier_limit",
        new_callable=AsyncMock,
        return_value=("starter", 50, True),
    )
    @patch(
        "app.services.match_quota.get_credited_match_count",
        new_callable=AsyncMock,
        return_value=14,
    )
    def test_starter_quota_fields(self, *_mocks):
        snap = asyncio.run(build_match_quota_snapshot("user-1", object()))
        assert snap["matches_used"] == 14
        assert snap["credited_count"] == 14
        assert snap["matches_limit"] == 50
        assert snap["matches_unlimited"] is False
        assert snap["remaining_quota"] == 36

    @patch(
        "app.services.match_quota.check_match_quota",
        new_callable=AsyncMock,
        return_value=(True, UNLIMITED_MATCHES - 14),
    )
    @patch(
        "app.services.match_quota.get_user_tier_limit",
        new_callable=AsyncMock,
        return_value=("super_standard", UNLIMITED_MATCHES, True),
    )
    @patch(
        "app.services.match_quota.get_credited_match_count",
        new_callable=AsyncMock,
        return_value=14,
    )
    def test_unlimited_tier_flag(self, *_mocks):
        snap = asyncio.run(build_match_quota_snapshot("user-1", object()))
        assert snap["matches_limit"] == UNLIMITED_MATCHES
        assert snap["matches_unlimited"] is True


class TestAssertMatchDeliveryQuota:
    @pytest.mark.asyncio
    @patch(
        "app.services.match_quota.check_match_quota",
        new_callable=AsyncMock,
        return_value=(False, 0),
    )
    @patch(
        "app.services.match_quota.get_user_tier_limit",
        new_callable=AsyncMock,
        return_value=("starter", 50, True),
    )
    async def test_raises_when_delivery_quota_exhausted(self, *_mocks):
        with pytest.raises(HTTPException) as exc:
            await assert_match_delivery_quota("user-1", MagicMock())
        assert exc.value.status_code == 403
        assert "50" in exc.value.detail

    @pytest.mark.asyncio
    @patch(
        "app.services.match_quota.check_match_quota",
        new_callable=AsyncMock,
        return_value=(True, 5),
    )
    async def test_superadmin_skips_check(self, mock_quota):
        await assert_match_delivery_quota(
            "user-1", MagicMock(), is_superadmin=True
        )
        mock_quota.assert_not_awaited()


class TestRefreshEndpointQuota:
    _QUOTA_SNAPSHOT = {
        "matches_used": 14,
        "credited_count": 14,
        "matches_limit": 50,
        "matches_unlimited": False,
        "remaining_quota": 36,
    }

    @patch(
        "app.api.v1.matches.build_match_quota_snapshot",
        new_callable=AsyncMock,
        return_value=_QUOTA_SNAPSHOT,
    )
    @patch(
        "app.api.v1.matches.get_latest_batch_for_user",
        new_callable=AsyncMock,
        return_value=("batch-x", "2026-05-22T10:00:00+00:00"),
    )
    @patch(
        "app.api.v1.matches.fetch_cached_batch_matches",
        new_callable=AsyncMock,
        return_value=[
            {
                "id": "m1",
                "job_id": "job-1",
                "score": 61.0,
                "vector_score": 30.0,
                "skill_score": 16.0,
                "bonus_score": 5.0,
                "matched_skills": [],
                "missing_skills": [],
                "explanation": "fit",
                "status": "new",
                "created_at": "2026-05-22T10:00:00Z",
                "jobs": {
                    "id": "job-1",
                    "title": "Analyst",
                    "company": "Acme",
                    "location": "Lusaka",
                    "description": "x",
                    "source": "manual",
                    "posted_at": "2026-05-01T00:00:00Z",
                    "is_active": True,
                },
            }
        ],
    )
    @patch(
        "app.api.v1.matches.run_on_demand_match_for_user",
        new_callable=AsyncMock,
    )
    def test_refresh_includes_quota_fields(
        self,
        mock_on_demand,
        mock_fetch,
        mock_latest,
        mock_quota,
        client,
        auth_headers,
    ):
        """Cached batch WITH rows is served as-is (no recompute)."""
        resp = client.post("/api/v1/matches/refresh", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["matches_used"] == 14
        assert body["matches_limit"] == 50
        assert body["matches_unlimited"] is False
        assert body["refresh_computing"] is False
        mock_on_demand.assert_not_called()

    @patch(
        "app.api.v1.matches.build_match_quota_snapshot",
        new_callable=AsyncMock,
        return_value=_QUOTA_SNAPSHOT,
    )
    @patch(
        "app.api.v1.matches.get_latest_batch_for_user",
        new_callable=AsyncMock,
        return_value=("batch-x", "2026-05-22T10:00:00+00:00"),
    )
    @patch(
        "app.api.v1.matches.fetch_cached_batch_matches",
        new_callable=AsyncMock,
        return_value=[],
    )
    @patch(
        "app.api.v1.matches._primary_cv_id",
        new_callable=AsyncMock,
        return_value="cv-1",
    )
    @patch(
        "app.api.v1.matches.run_on_demand_match_for_user",
        new_callable=AsyncMock,
    )
    def test_refresh_recomputes_when_cached_batch_is_empty(
        self,
        mock_on_demand,
        mock_cv,
        mock_fetch,
        mock_latest,
        mock_quota,
        client,
        auth_headers,
    ):
        """Regression (2026-07-02): an existing-but-empty batch previously made
        refresh a success-shaped no-op — the user stayed at zero matches while
        the endpoint reported the queue was up to date. Empty cache must fall
        through to the on-demand recompute."""
        resp = client.post("/api/v1/matches/refresh", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["refresh_computing"] is True
        mock_on_demand.assert_awaited_once()
