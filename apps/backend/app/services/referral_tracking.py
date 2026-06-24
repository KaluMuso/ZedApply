"""Referral click tracking and anti-fraud helpers."""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from supabase import Client

from app.services.referral import resolve_referrer_user_id

logger = logging.getLogger(__name__)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


def record_referral_click(
    supabase: Client,
    *,
    referral_ref: str,
    ip: str | None,
    user_agent: str | None,
    device_id: str | None,
    landing_path: str,
) -> str | None:
    """Log click; return referrer user id if valid."""
    referrer_id = resolve_referrer_user_id(referral_ref, supabase)
    if not referrer_id:
        return None
    code = referral_ref.strip().upper()[:12]
    ip_hash = _hash(ip or "unknown")
    device_hash = _hash(device_id or user_agent or "unknown")

    dup = (
        supabase.table("referral_clicks")
        .select("id")
        .eq("referrer_user_id", referrer_id)
        .eq("ip_hash", ip_hash)
        .eq("device_hash", device_hash)
        .limit(1)
        .execute()
    )
    if dup.data:
        return referrer_id

    supabase.table("referral_clicks").insert(
        {
            "referrer_user_id": referrer_id,
            "referral_code": code,
            "ip_hash": ip_hash,
            "device_hash": device_hash,
            "user_agent": (user_agent or "")[:500],
            "landing_path": landing_path[:200],
        }
    ).execute()
    return referrer_id


def is_self_referral(referrer_id: str, new_user_id: str) -> bool:
    return referrer_id == new_user_id
