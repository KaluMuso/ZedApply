"""Atomic employer contact quota reserve/release."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.employer_tier_gating import release_contact_quota, reserve_contact_quota


class TestReserveContactQuota:
    @pytest.mark.asyncio
    async def test_success_returns_new_used_count(self):
        supabase = MagicMock()
        supabase.rpc.return_value.execute.return_value = MagicMock(
            data={"ok": True, "contacts_used": 3, "tier": "lite"}
        )
        used = await reserve_contact_quota("emp-1", supabase)
        assert used == 3
        supabase.rpc.assert_called_with(
            "try_increment_employer_contact_usage",
            {"p_employer_id": "emp-1"},
        )

    @pytest.mark.asyncio
    async def test_quota_exceeded_raises_403(self):
        supabase = MagicMock()
        supabase.rpc.return_value.execute.return_value = MagicMock(
            data={
                "ok": False,
                "reason": "quota_exceeded",
                "tier": "lite",
                "contacts_used": 5,
            }
        )
        with pytest.raises(HTTPException) as exc:
            await reserve_contact_quota("emp-1", supabase)
        assert exc.value.status_code == 403
        assert "limit reached" in exc.value.detail.lower()

    @pytest.mark.asyncio
    async def test_inactive_subscription_raises_402(self):
        supabase = MagicMock()
        supabase.rpc.return_value.execute.return_value = MagicMock(
            data={"ok": False, "reason": "inactive_subscription"}
        )
        with pytest.raises(HTTPException) as exc:
            await reserve_contact_quota("emp-1", supabase)
        assert exc.value.status_code == 402


class TestReleaseContactQuota:
    @pytest.mark.asyncio
    async def test_calls_release_rpc(self):
        supabase = MagicMock()
        await release_contact_quota("emp-1", supabase)
        supabase.rpc.assert_called_with(
            "release_employer_contact_usage",
            {"p_employer_id": "emp-1"},
        )
