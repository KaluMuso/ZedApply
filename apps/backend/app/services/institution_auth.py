"""Institution admin membership checks."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from supabase import Client

_WRITE_ROLES = frozenset({"owner", "admin", "coordinator"})
_ADMIN_ROLES = frozenset({"owner", "admin"})


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


async def load_institution_membership(
    user_id: str,
    institution_id: str,
    supabase: Client,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Return (institution_id, institution row, admin seat)."""
    seat_res = (
        supabase.table("institution_admins")
        .select("id, role, institution_id")
        .eq("user_id", user_id)
        .eq("institution_id", institution_id)
        .limit(1)
        .execute()
    )
    seat = _first_row(seat_res.data)
    if not seat:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not an admin of this institution",
        )

    inst_res = (
        supabase.table("training_institutions")
        .select("*")
        .eq("id", institution_id)
        .limit(1)
        .execute()
    )
    institution = _first_row(inst_res.data)
    if not institution:
        raise HTTPException(status_code=404, detail="Institution not found")

    return institution_id, institution, seat


async def load_any_institution_membership(
    user_id: str,
    supabase: Client,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Return first institution the user administers."""
    seat_res = (
        supabase.table("institution_admins")
        .select("id, role, institution_id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    seat = _first_row(seat_res.data)
    if not seat:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not registered as an institution admin",
        )
    return await load_institution_membership(
        user_id, str(seat["institution_id"]), supabase
    )


def assert_institution_role(seat: dict[str, Any], allowed: frozenset[str], detail: str) -> None:
    if seat.get("role") not in allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
