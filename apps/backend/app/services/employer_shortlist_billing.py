"""Lenco verification for employer shortlist credit packs (K2,500 / 20 unlocks)."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.schemas.employer import (
    EMPLOYER_SHORTLIST_PACK_CREDITS,
    EMPLOYER_SHORTLIST_PACK_PRICE_NGWEE,
)
from app.services.employer_shortlist_credits import add_shortlist_credits, get_shortlist_wallet
from app.services.lenco import (
    LencoApiError,
    amount_to_ngwee,
    fetch_collection_status,
    map_lenco_payment_method,
    normalize_collection_status,
)

logger = logging.getLogger(__name__)


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def _parse_shortlist_reference(reference: str) -> str | None:
    """Extract employer_id from zedapply-empshort-{uuid}-... references."""
    parts = reference.split("-")
    if len(parts) < 4 or parts[0] != "zedapply" or parts[1] != "empshort":
        return None
    candidate = "-".join(parts[2:7]) if len(parts) >= 7 else parts[2]
    if len(candidate) == 36:
        return candidate
    return parts[2] if len(parts[2]) == 36 else None


def build_shortlist_pack_reference(employer_id: str, timestamp: int) -> str:
    return f"zedapply-empshort-{employer_id}-{timestamp}"


async def verify_employer_shortlist_lenco_payment(
    supabase: Client,
    *,
    employer_id: str,
    user_id: str,
    reference: str,
) -> tuple[int, dict[str, Any]]:
    ref_employer = _parse_shortlist_reference(reference)
    if ref_employer and ref_employer != employer_id:
        return 403, {"detail": "Payment reference does not match your employer"}

    expected = EMPLOYER_SHORTLIST_PACK_PRICE_NGWEE
    credits = EMPLOYER_SHORTLIST_PACK_CREDITS

    payment = (
        supabase.table("payments")
        .select("*")
        .eq("user_id", user_id)
        .eq("provider_ref", reference)
        .limit(1)
        .execute()
    )
    pay_row = _first_row(payment.data)
    if pay_row and pay_row.get("status") == "completed":
        wallet = get_shortlist_wallet(supabase, employer_id)
        return 200, {
            "status": "completed",
            "reference": reference,
            "credits_added": 0,
            "credits_balance": int(wallet.get("credits_balance") or 0),
            "message": "Payment already verified.",
        }

    try:
        collection = await fetch_collection_status(reference)
    except LencoApiError as exc:
        if exc.status_code == 404:
            return 502, {"detail": "Payment reference not found at Lenco."}
        return 502, {"detail": "Could not verify payment with Lenco."}

    lenco_status = normalize_collection_status(collection)
    amount_ngwee = amount_to_ngwee(collection) or expected
    method_label = map_lenco_payment_method(collection)

    if lenco_status == "failed":
        return 402, {
            "detail": collection.get("reasonForFailure") or "Payment failed at Lenco."
        }

    if lenco_status == "processing":
        wallet = get_shortlist_wallet(supabase, employer_id)
        return 202, {
            "status": "processing",
            "reference": reference,
            "credits_added": 0,
            "credits_balance": int(wallet.get("credits_balance") or 0),
            "message": "Payment is processing; credits apply when Lenco confirms.",
        }

    if amount_ngwee < expected:
        return 402, {"detail": f"Insufficient amount: expected K{expected // 100}"}

    now = datetime.now(timezone.utc)
    webhook_data = {
        **collection,
        "employer_id": employer_id,
        "product": "employer_shortlist_pack",
        "credits": credits,
    }

    if not pay_row:
        sub_user = (
            supabase.table("subscriptions")
            .select("id")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        sub_id = (_first_row(sub_user.data) or {}).get("id")
        supabase.table("payments").insert(
            {
                "user_id": user_id,
                "subscription_id": sub_id,
                "amount": amount_ngwee,
                "currency": "ZMW",
                "payment_method": method_label,
                "provider": "lenco",
                "provider_ref": reference,
                "status": "completed",
                "completed_at": now.isoformat(),
                "webhook_data": webhook_data,
            }
        ).execute()
    else:
        supabase.table("payments").update(
            {
                "status": "completed",
                "completed_at": now.isoformat(),
                "webhook_data": webhook_data,
            }
        ).eq("id", pay_row["id"]).execute()

    wallet = add_shortlist_credits(supabase, employer_id=employer_id, credits=credits)
    balance = int(wallet.get("credits_balance") or 0)

    return 200, {
        "status": "completed",
        "reference": reference,
        "credits_added": credits,
        "credits_balance": balance,
        "message": f"{credits} shortlist credits added (K{expected // 100} pack).",
    }
