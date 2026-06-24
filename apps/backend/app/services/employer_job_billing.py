"""Lenco verification for employer pay-per-job listing fees."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.schemas.employer import EMPLOYER_JOB_POST_PRICE_NGWEE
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


def _parse_job_reference(reference: str) -> tuple[str, str] | None:
    """Extract employer_id and job_id from zedapply-empjob-{uuid}-{uuid}-... refs."""
    parts = reference.split("-")
    if len(parts) < 12 or parts[0] != "zedapply" or parts[1] != "empjob":
        return None
    employer_id = "-".join(parts[2:7])
    job_id = "-".join(parts[7:12])
    if len(employer_id) != 36 or len(job_id) != 36:
        return None
    return employer_id, job_id


async def publish_paid_employer_job(
    supabase: Client,
    *,
    job_id: str,
    paid_at: datetime,
) -> None:
    supabase.table("jobs").update(
        {
            "is_active": True,
            "admin_published": True,
            "listing_paid_at": paid_at.isoformat(),
        }
    ).eq("id", job_id).execute()


async def verify_employer_job_lenco_payment(
    supabase: Client,
    *,
    employer_id: str,
    user_id: str,
    job_id: str,
    reference: str,
) -> tuple[int, dict[str, Any]]:
    parsed = _parse_job_reference(reference)
    if parsed:
        ref_employer, ref_job = parsed
        if ref_employer != employer_id or ref_job != job_id:
            return 403, {"detail": "Payment reference does not match this job listing"}

    job = (
        supabase.table("jobs")
        .select("id, employer_id, listing_paid_at, title")
        .eq("id", job_id)
        .eq("employer_id", employer_id)
        .limit(1)
        .execute()
    )
    job_row = _first_row(job.data)
    if not job_row:
        return 404, {"detail": "Job listing not found"}

    if job_row.get("listing_paid_at"):
        return 200, {
            "status": "completed",
            "job_id": job_id,
            "reference": reference,
            "message": "Listing already published.",
        }

    expected = EMPLOYER_JOB_POST_PRICE_NGWEE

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
        await publish_paid_employer_job(
            supabase,
            job_id=job_id,
            paid_at=datetime.now(timezone.utc),
        )
        return 200, {
            "status": "completed",
            "job_id": job_id,
            "reference": reference,
            "message": "Job listing published.",
        }

    try:
        collection = await fetch_collection_status(reference)
    except LencoApiError as exc:
        if exc.status_code == 404:
            return 502, {"detail": "Payment reference not found at Lenco."}
        return 502, {"detail": "Could not verify payment with Lenco."}

    lenco_status = normalize_collection_status(collection)
    amount_ngwee = amount_to_ngwee(collection) or expected
    lenco_ref = collection.get("lencoReference") or collection.get("id")
    method_label = map_lenco_payment_method(collection)

    if lenco_status == "failed":
        return 402, {
            "detail": collection.get("reasonForFailure") or "Payment failed at Lenco."
        }

    if lenco_status == "processing":
        return 202, {
            "status": "processing",
            "job_id": job_id,
            "reference": reference,
            "message": "Payment is processing; listing publishes when Lenco confirms.",
        }

    if amount_ngwee < expected:
        return 402, {"detail": f"Insufficient amount: expected K{expected // 100}"}

    now = datetime.now(timezone.utc)
    webhook_data = {
        **collection,
        "employer_id": employer_id,
        "employer_job_id": job_id,
        "product": "employer_job_listing",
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

    await publish_paid_employer_job(supabase, job_id=job_id, paid_at=now)

    title = job_row.get("title") or "Your job"
    return 200, {
        "status": "completed",
        "job_id": job_id,
        "reference": reference,
        "message": f'"{title}" is live — candidates can now be matched.',
    }
