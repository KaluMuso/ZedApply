"""Employer shortlist credit wallet — balance read/add/debit."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.schemas.employer import EMPLOYER_SHORTLIST_PACK_CREDITS


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def get_shortlist_wallet(supabase: Client, employer_id: str) -> dict[str, Any]:
    res = (
        supabase.table("employer_shortlist_wallets")
        .select("employer_id, credits_balance, credits_purchased_total")
        .eq("employer_id", employer_id)
        .limit(1)
        .execute()
    )
    row = _first_row(res.data)
    if row:
        return row
    return {
        "employer_id": employer_id,
        "credits_balance": 0,
        "credits_purchased_total": 0,
    }


def add_shortlist_credits(
    supabase: Client,
    *,
    employer_id: str,
    credits: int,
) -> dict[str, Any]:
    wallet = get_shortlist_wallet(supabase, employer_id)
    new_balance = int(wallet.get("credits_balance") or 0) + credits
    new_purchased = int(wallet.get("credits_purchased_total") or 0) + credits
    now = datetime.now(timezone.utc).isoformat()

    existing = (
        supabase.table("employer_shortlist_wallets")
        .select("employer_id")
        .eq("employer_id", employer_id)
        .limit(1)
        .execute()
    )
    payload = {
        "credits_balance": new_balance,
        "credits_purchased_total": new_purchased,
        "updated_at": now,
    }
    if _first_row(existing.data):
        supabase.table("employer_shortlist_wallets").update(payload).eq(
            "employer_id", employer_id
        ).execute()
    else:
        supabase.table("employer_shortlist_wallets").insert(
            {"employer_id": employer_id, **payload}
        ).execute()
    return get_shortlist_wallet(supabase, employer_id)


def debit_shortlist_credit(supabase: Client, *, employer_id: str) -> int:
    wallet = get_shortlist_wallet(supabase, employer_id)
    balance = int(wallet.get("credits_balance") or 0)
    if balance < 1:
        return balance
    new_balance = balance - 1
    supabase.table("employer_shortlist_wallets").update(
        {
            "credits_balance": new_balance,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("employer_id", employer_id).execute()
    return new_balance


def default_pack_credits() -> int:
    return EMPLOYER_SHORTLIST_PACK_CREDITS
