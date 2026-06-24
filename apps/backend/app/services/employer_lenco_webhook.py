"""Server-side employer subscription activation via Lenco webhooks."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.schemas.employer import EMPLOYER_TIER_PRICES
from app.services.employer_billing import (
    _parse_employer_reference,
    activate_employer_subscription,
)

logger = logging.getLogger(__name__)

_PAYMENT_KIND = "employer_subscription"
_PAYMENT_SELECT = "id, user_id, amount, status, provider_ref, webhook_data"


def is_employer_lenco_reference(reference: str) -> bool:
    return bool(reference and reference.startswith("zedapply-emp-"))


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def resolve_employer_tier_from_amount(amount_ngwee: int) -> str:
    if amount_ngwee >= EMPLOYER_TIER_PRICES["pro"]:
        return "pro"
    return "lite"


def resolve_employer_tier(payment: dict[str, Any], amount_ngwee: int) -> str:
    stored = payment.get("webhook_data")
    if isinstance(stored, dict):
        tier = stored.get("employer_tier")
        if isinstance(tier, str) and tier in EMPLOYER_TIER_PRICES:
            return tier
    return resolve_employer_tier_from_amount(amount_ngwee)


def find_employer_payment(
    supabase: Client,
    *,
    company_ref: str,
    lenco_ref: str | None = None,
) -> dict[str, Any] | None:
    by_ref = (
        supabase.table("payments")
        .select(_PAYMENT_SELECT)
        .eq("provider_ref", company_ref)
        .limit(1)
        .execute()
    )
    row = _first_row(by_ref.data)
    if row:
        return row

    if lenco_ref:
        by_lenco = (
            supabase.table("payments")
            .select(_PAYMENT_SELECT)
            .eq("provider_ref", lenco_ref)
            .limit(1)
            .execute()
        )
        return _first_row(by_lenco.data)
    return None


def _billing_user_for_employer(supabase: Client, employer_id: str) -> str | None:
    seats = (
        supabase.table("employer_users")
        .select("user_id, role")
        .eq("employer_id", employer_id)
        .execute()
    )
    rows = seats.data or []
    for preferred in ("owner", "admin"):
        for row in rows:
            if row.get("role") == preferred and row.get("user_id"):
                return str(row["user_id"])
    return str(rows[0]["user_id"]) if rows else None


def ensure_pending_employer_payment(
    supabase: Client,
    *,
    company_ref: str,
    amount_ngwee: int,
    webhook_payload: dict[str, Any],
) -> dict[str, Any] | None:
    """Create a pending row when the webhook beats checkout (legacy path)."""
    employer_id = _parse_employer_reference(company_ref)
    if not employer_id:
        return None

    existing = find_employer_payment(supabase, company_ref=company_ref)
    if existing:
        return existing

    user_id = _billing_user_for_employer(supabase, employer_id)
    if not user_id:
        logger.warning(
            "Employer Lenco webhook: no billing user for employer %s ref=%s",
            employer_id,
            company_ref,
        )
        return None

    tier = resolve_employer_tier_from_amount(amount_ngwee)
    insert = (
        supabase.table("payments")
        .insert(
            {
                "user_id": user_id,
                "subscription_id": None,
                "amount": amount_ngwee,
                "currency": "ZMW",
                "payment_method": "lenco",
                "provider": "lenco",
                "provider_ref": company_ref,
                "status": "pending",
                "webhook_data": {
                    **webhook_payload,
                    "employer_id": employer_id,
                    "employer_tier": tier,
                    "payment_kind": _PAYMENT_KIND,
                },
            }
        )
        .execute()
    )
    return _first_row(insert.data)


def create_pending_employer_payment(
    supabase: Client,
    *,
    user_id: str,
    employer_id: str,
    tier: str,
    reference: str,
    amount_ngwee: int,
) -> dict[str, Any] | None:
    existing = find_employer_payment(supabase, company_ref=reference)
    if existing:
        return existing

    insert = (
        supabase.table("payments")
        .insert(
            {
                "user_id": user_id,
                "subscription_id": None,
                "amount": amount_ngwee,
                "currency": "ZMW",
                "payment_method": "lenco",
                "provider": "lenco",
                "provider_ref": reference,
                "status": "pending",
                "webhook_data": {
                    "employer_id": employer_id,
                    "employer_tier": tier,
                    "payment_kind": _PAYMENT_KIND,
                },
            }
        )
        .execute()
    )
    return _first_row(insert.data)


async def process_employer_lenco_webhook(
    supabase: Client,
    fields: dict[str, Any],
    payload: dict[str, Any],
) -> dict[str, str]:
    company_ref = fields.get("company_ref") or ""
    payment = find_employer_payment(
        supabase,
        company_ref=company_ref,
        lenco_ref=fields.get("lenco_ref"),
    )
    if not payment and fields.get("is_paid"):
        amount_for_insert = fields.get("amount_ngwee") or 0
        if amount_for_insert > 0:
            payment = ensure_pending_employer_payment(
                supabase,
                company_ref=company_ref,
                amount_ngwee=amount_for_insert,
                webhook_payload=payload,
            )

    if not payment:
        logger.warning(
            "Employer Lenco webhook: no matching payment for ref=%s",
            company_ref,
        )
        return {"status": "no_matching_payment"}

    payment_id = payment["id"]
    stored = payment.get("webhook_data") if isinstance(payment.get("webhook_data"), dict) else {}
    employer_id = stored.get("employer_id") or _parse_employer_reference(company_ref)
    if not employer_id:
        logger.warning("Employer Lenco webhook: could not resolve employer_id ref=%s", company_ref)
        return {"status": "no_matching_payment"}

    if fields.get("is_settled"):
        supabase.table("payments").update({"webhook_data": payload}).eq("id", payment_id).execute()
        logger.info("Employer Lenco webhook: collection.settled payment %s", payment_id)
        return {"status": "settled"}

    if payment.get("status") == "completed":
        logger.info("Employer Lenco webhook: payment %s already processed", payment_id)
        return {"status": "already_processed"}

    if fields.get("is_paid"):
        amount_ngwee = fields.get("amount_ngwee") or payment["amount"]
        tier = resolve_employer_tier(payment, int(amount_ngwee))
        now = datetime.now(timezone.utc)

        claim_result = (
            supabase.table("payments")
            .update(
                {
                    "status": "completed",
                    "provider_ref": fields.get("lenco_ref") or company_ref,
                    "webhook_data": {
                        **payload,
                        "employer_id": employer_id,
                        "employer_tier": tier,
                        "payment_kind": _PAYMENT_KIND,
                    },
                    "completed_at": now.isoformat(),
                }
            )
            .eq("id", payment_id)
            .eq("status", "pending")
            .execute()
        )
        if not claim_result.data:
            logger.info(
                "Employer Lenco webhook: payment %s already claimed concurrently",
                payment_id,
            )
            return {"status": "already_processed"}

        await activate_employer_subscription(
            supabase,
            employer_id=employer_id,
            tier=tier,
            lenco_ref=fields.get("lenco_ref"),
        )
        logger.info(
            "Employer Lenco payment completed: employer=%s tier=%s",
            employer_id,
            tier,
        )
        return {"status": "completed"}

    if fields.get("is_failed"):
        supabase.table("payments").update(
            {"status": "failed", "webhook_data": payload}
        ).eq("id", payment_id).execute()
        logger.info("Employer Lenco payment failed: employer=%s", employer_id)
        return {"status": "failed"}

    supabase.table("payments").update({"webhook_data": payload}).eq("id", payment_id).execute()
    return {"status": "pending"}
