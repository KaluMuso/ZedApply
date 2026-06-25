"""Institution invite token generation and redemption."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client


INVITE_TTL_DAYS = 30


class InstitutionInviteError(Exception):
    """Invite redemption rejected (wrong identity, already used, etc.)."""

    def __init__(self, message: str, *, status_code: int = 403) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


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


def _normalize_email(value: str | None) -> str:
    return str(value or "").strip().lower()


def _assert_invite_identity(
    invite: dict[str, Any],
    *,
    redeemer_phone: str | None,
    redeemer_email: str | None,
) -> None:
    """Reject redemption when invite is bound to a different phone or email."""
    bound_phone = invite.get("phone")
    bound_email = invite.get("email")
    if not bound_phone and not bound_email:
        return
    if bound_phone and bound_phone != redeemer_phone:
        raise InstitutionInviteError(
            "Invite not valid for this phone number",
            status_code=403,
        )
    if bound_email and _normalize_email(bound_email) != _normalize_email(redeemer_email):
        raise InstitutionInviteError(
            "Invite not valid for this email",
            status_code=403,
        )


def redeem_institution_invite(
    user_id: str,
    invite_token: str,
    supabase: Client,
    *,
    redeemer_phone: str | None = None,
    redeemer_email: str | None = None,
) -> dict[str, Any] | None:
    """Attach user to institution from invite token. Idempotent if already member."""
    now_iso = datetime.now(timezone.utc).isoformat()
    invite_res = (
        supabase.table("institution_invites")
        .select("*")
        .eq("token", invite_token)
        .limit(1)
        .execute()
    )
    if not invite_res.data:
        return None

    invite = invite_res.data[0]
    if invite.get("expires_at", "") < now_iso:
        return None

    if invite.get("redeemed_at"):
        if invite.get("redeemed_by_user_id") == user_id:
            return invite
        raise InstitutionInviteError(
            "Invite already redeemed",
            status_code=409,
        )

    user_res = (
        supabase.table("users")
        .select("phone, email")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    user_row = user_res.data[0] if user_res.data else {}
    phone = redeemer_phone or user_row.get("phone")
    email = redeemer_email or user_row.get("email")
    _assert_invite_identity(invite, redeemer_phone=phone, redeemer_email=email)

    claim = (
        supabase.table("institution_invites")
        .update(
            {
                "redeemed_by_user_id": user_id,
                "redeemed_at": now_iso,
            }
        )
        .eq("id", invite["id"])
        .is_("redeemed_at", "null")
        .execute()
    )
    if not claim.data:
        recheck = (
            supabase.table("institution_invites")
            .select("redeemed_by_user_id")
            .eq("id", invite["id"])
            .limit(1)
            .execute()
        )
        winner = (recheck.data or [{}])[0].get("redeemed_by_user_id")
        if winner == user_id:
            pass
        elif winner:
            raise InstitutionInviteError(
                "Invite already redeemed",
                status_code=409,
            )
        else:
            return None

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

    supabase.table("users").update({"is_student": True}).eq("id", user_id).execute()
    return invite
