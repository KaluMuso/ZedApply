"""Institution invite redemption — identity binding and single-use."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.institution_invites import (
    InstitutionInviteError,
    redeem_institution_invite,
)
from tests.test_track4b import MemorySupabase


def _invite_row(*, phone: str | None = "+260971111111", email: str | None = None):
    expires = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    return {
        "id": "inv-1",
        "token": "tok-abc",
        "institution_id": "inst-1",
        "cohort_id": "cohort-1",
        "phone": phone,
        "email": email,
        "expires_at": expires,
        "redeemed_at": None,
        "redeemed_by_user_id": None,
    }


@pytest.mark.asyncio
async def test_redeem_rejects_wrong_phone():
    supabase = MemorySupabase(
        {
            "institution_invites": [_invite_row(phone="+260971111111")],
            "users": [{"id": "u-attacker", "phone": "+260972222222", "email": "a@x.com"}],
            "institution_members": [],
        }
    )
    with pytest.raises(InstitutionInviteError, match="phone"):
        redeem_institution_invite(
            "u-attacker",
            "tok-abc",
            supabase,
            redeemer_phone="+260972222222",
        )


@pytest.mark.asyncio
async def test_redeem_accepts_matching_phone():
    supabase = MemorySupabase(
        {
            "institution_invites": [_invite_row(phone="+260971111111")],
            "users": [{"id": "u-student", "phone": "+260971111111", "email": "s@x.com"}],
            "institution_members": [],
        }
    )
    result = redeem_institution_invite(
        "u-student",
        "tok-abc",
        supabase,
        redeemer_phone="+260971111111",
    )
    assert result is not None
    members = supabase.rows("institution_members")
    assert len(members) == 1
    assert members[0]["user_id"] == "u-student"
    assert members[0]["institution_id"] == "inst-1"


@pytest.mark.asyncio
async def test_redeem_rejects_second_user_after_claim():
    invite = _invite_row(phone="+260971111111")
    supabase = MemorySupabase(
        {
            "institution_invites": [dict(invite)],
            "users": [
                {"id": "u-first", "phone": "+260971111111", "email": "s@x.com"},
                {"id": "u-second", "phone": "+260971111111", "email": "s2@x.com"},
            ],
            "institution_members": [],
        }
    )
    redeem_institution_invite(
        "u-first",
        "tok-abc",
        supabase,
        redeemer_phone="+260971111111",
    )
    with pytest.raises(InstitutionInviteError, match="already redeemed"):
        redeem_institution_invite(
            "u-second",
            "tok-abc",
            supabase,
            redeemer_phone="+260971111111",
        )
