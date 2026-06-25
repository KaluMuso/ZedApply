"""Institution invite token generation and redemption."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client


INVITE_TTL_DAYS = 30


def generate_invite_token() -> str:
    return secrets.token_urlsafe(24)


def build_invite_url(token: str, *, frontend_base: str = "https://zedapply.com") -> str:
    base = frontend_base.rstrip("/")
    return f"{base}/auth?invite={token}"


def create_invite_row(
    *,
    institution_id: str,
    cohort_id: str | None,
    phone: str | None,
    email: str | None,
    full_name: str | None,
    created_by_user_id: str | None,
    supabase: Client,
    ttl_days: int = INVITE_TTL_DAYS,
) -> dict[str, Any]:
    token = generate_invite_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=ttl_days)
    payload = {
        "institution_id": institution_id,
        "cohort_id": cohort_id,
        "token": token,
        "phone": phone,
        "email": str(email) if email else None,
        "full_name": full_name,
        "expires_at": expires_at.isoformat(),
        "created_by_user_id": created_by_user_id,
    }
    ins = supabase.table("institution_invites").insert(payload).execute()
    row = ins.data[0] if ins.data else payload
    row["invite_url"] = build_invite_url(token)
    return row


def redeem_institution_invite(
    user_id: str,
    invite_token: str,
    supabase: Client,
) -> dict[str, Any] | None:
    """Attach user to institution from invite token. Idempotent if already member."""
    now_iso = datetime.now(timezone.utc).isoformat()
    invite_res = (
        supabase.table("institution_invites")
        .select("*")
        .eq("token", invite_token)
        .is_("redeemed_at", "null")
        .gte("expires_at", now_iso)
        .limit(1)
        .execute()
    )
    if not invite_res.data:
        return None

    invite = invite_res.data[0]
    institution_id = invite["institution_id"]
    cohort_id = invite.get("cohort_id")

    existing = (
        supabase.table("institution_members")
        .select("id, status")
        .eq("institution_id", institution_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if existing.data:
        member_id = existing.data[0]["id"]
        supabase.table("institution_members").update(
            {
                "status": "active",
                "cohort_id": cohort_id,
                "joined_at": now_iso,
            }
        ).eq("id", member_id).execute()
    else:
        supabase.table("institution_members").insert(
            {
                "institution_id": institution_id,
                "user_id": user_id,
                "cohort_id": cohort_id,
                "role": "student",
                "status": "active",
                "joined_at": now_iso,
            }
        ).execute()

    supabase.table("institution_invites").update(
        {
            "redeemed_by_user_id": user_id,
            "redeemed_at": now_iso,
        }
    ).eq("id", invite["id"]).execute()

    supabase.table("users").update({"is_student": True}).eq("id", user_id).execute()
    return invite
