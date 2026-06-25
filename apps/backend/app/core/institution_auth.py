"""Institution membership helpers for the training portal."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from supabase import Client


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


async def load_institution_membership(
    user_id: str,
    supabase: Client,
    *,
    require_staff: bool = False,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Return (institution_id, institution_row, member_row) for the caller."""
    member_res = (
        supabase.table("institution_members")
        .select("id, institution_id, cohort_id, role, status")
        .eq("user_id", user_id)
        .eq("status", "active")
        .limit(1)
        .execute()
    )
    member = _first_row(member_res.data)
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active institution membership",
        )
    if require_staff and member.get("role") not in {"counselor", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institution staff access required",
        )

    inst_res = (
        supabase.table("institutions")
        .select("*")
        .eq("id", member["institution_id"])
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    institution = _first_row(inst_res.data)
    if not institution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Institution not found or inactive",
        )
    return str(member["institution_id"]), institution, member
