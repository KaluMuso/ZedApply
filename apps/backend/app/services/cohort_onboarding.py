"""Automated profile creation, matching, and WhatsApp onboarding for cohorts."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.services.batch_matching import run_on_demand_match_for_user
from app.services.embedding import generate_embedding
from app.services.embedding_inputs import build_cv_embedding_text, cv_task_type
from app.services.referral import generate_referral_code
from app.services.whatsapp import send_whatsapp_message

logger = logging.getLogger(__name__)

COHORT_MATCH_LIMIT = 20
_PLACEMENT_TYPES = frozenset({
    "internship", "apprenticeship", "industrial_attachment",
    "graduate_placement", "part_time", "temporary",
})


def _first_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def _build_parsed_data(member: dict[str, Any], institution_name: str) -> dict[str, Any]:
    trade = member.get("trade") or member.get("program") or "Trade"
    program = member.get("program") or trade
    skills = member.get("skills") or []
    summary = (
        f"{member.get('full_name')} — {program} student at {institution_name}. "
        f"Trade focus: {trade}. Skills: {', '.join(skills[:10]) or 'developing'}."
    )
    return {
        "full_name": member.get("full_name"),
        "phone": member.get("phone"),
        "email": member.get("email"),
        "location": None,
        "years_experience": 0,
        "skills": skills,
        "experience_summary": summary,
        "education": program,
        "confidence": 0.6,
        "sections": {
            "professional_summary": {"text": summary},
            "education": [{
                "degree": program,
                "institution": institution_name,
                "location": None,
                "start_date": None,
                "end_date": None,
            }],
            "skills": [{"name": s} for s in skills[:25]],
        },
    }


async def provision_cohort_member_user(
    supabase: Client,
    *,
    member: dict[str, Any],
    institution_id: str,
) -> str:
    """Create or link user for a cohort member. Returns user_id."""
    phone = member["phone"]
    existing = (
        supabase.table("users")
        .select("id")
        .eq("phone", phone)
        .limit(1)
        .execute()
    )
    row = _first_row(existing.data)
    if row:
        user_id = str(row["id"])
        supabase.table("users").update({
            "is_student": True,
            "training_institution_id": institution_id,
            "full_name": member.get("full_name") or None,
        }).eq("id", user_id).execute()
        return user_id

    referral_code = generate_referral_code(supabase)
    insert = supabase.table("users").insert({
        "phone": phone,
        "email": member.get("email") or f"cohort+{uuid.uuid4().hex[:8]}@provisioned.zedapply.local",
        "full_name": member.get("full_name"),
        "role": "user",
        "is_student": True,
        "training_institution_id": institution_id,
        "referral_code": referral_code,
        "whatsapp_number": phone,
        "whatsapp_verified": False,
        "preferred_notification_channel": "whatsapp",
    }).execute()
    user = _first_row(insert.data)
    if not user:
        raise RuntimeError(f"Failed to create user for {phone}")

    user_id = str(user["id"])
    supabase.table("subscriptions").insert({
        "user_id": user_id,
        "tier": "free",
        "status": "active",
    }).execute()
    return user_id


async def create_cohort_cv(
    supabase: Client,
    *,
    user_id: str,
    member: dict[str, Any],
    institution_name: str,
) -> str:
    """Create a synthetic primary CV from cohort CSV fields."""
    parsed = _build_parsed_data(member, institution_name)
    embed_text = parsed["experience_summary"]
    embedding = await generate_embedding(
        build_cv_embedding_text(embed_text),
        supabase=supabase,
        task_type=cv_task_type(),
    )

    cv_id = str(uuid.uuid4())
    supabase.table("cvs").insert({
        "id": cv_id,
        "user_id": user_id,
        "file_url": f"cohort-provisioned://{cv_id}",
        "file_type": "pdf",
        "raw_text": embed_text,
        "parsed_data": parsed,
        "embedding": embedding,
        "parsing_confidence": 0.6,
        "is_primary": True,
    }).execute()
    return cv_id


async def send_cohort_onboarding_whatsapp(
    phone: str,
    *,
    full_name: str | None,
    institution_name: str,
    match_count: int,
) -> bool:
    """Send WhatsApp welcome + match summary to a cohort student."""
    first = (full_name or "there").strip().split()[0] or "there"
    text = (
        f"Hi {first}! 👋 Welcome to *ZedApply* via *{institution_name}*.\n\n"
        "We've created your profile and matched you against "
        f"*{match_count}* apprenticeship & internship opportunities across Zambia.\n\n"
        "Open https://www.zedapply.com/matches to view your matches "
        "and complete your profile. 🇿🇲"
    )
    try:
        await send_whatsapp_message(phone, text)
        return True
    except Exception:
        logger.warning("cohort onboarding WhatsApp failed for %s", phone[:8], exc_info=True)
        return False


async def onboard_cohort_member(
    supabase: Client,
    *,
    member_id: str,
    institution_id: str,
    institution_name: str,
) -> dict[str, Any]:
    """Full automation: user → CV → match → WhatsApp."""
    res = (
        supabase.table("cohort_members")
        .select("*")
        .eq("id", member_id)
        .limit(1)
        .execute()
    )
    member = _first_row(res.data)
    if not member:
        raise ValueError("Member not found")

    user_id = member.get("user_id")
    if not user_id:
        user_id = await provision_cohort_member_user(
            supabase, member=member, institution_id=institution_id
        )
        supabase.table("cohort_members").update({"user_id": user_id}).eq(
            "id", member_id
        ).execute()

    cv_id = member.get("cv_id")
    if not cv_id:
        cv_id = await create_cohort_cv(
            supabase,
            user_id=str(user_id),
            member=member,
            institution_name=institution_name,
        )
        supabase.table("cohort_members").update({"cv_id": cv_id}).eq(
            "id", member_id
        ).execute()

    batch_id, stored = await run_on_demand_match_for_user(
        str(user_id), str(cv_id), supabase, limit=COHORT_MATCH_LIMIT
    )

    now = datetime.now(timezone.utc).isoformat()
    whatsapp_sent = False
    if not member.get("onboarding_whatsapp_sent_at"):
        whatsapp_sent = await send_cohort_onboarding_whatsapp(
            member["phone"],
            full_name=member.get("full_name"),
            institution_name=institution_name,
            match_count=stored,
        )
        if whatsapp_sent:
            supabase.table("cohort_members").update({
                "onboarding_whatsapp_sent_at": now,
                "placement_status": "matched" if stored > 0 else "pending",
                "matched_at": now if stored > 0 else None,
            }).eq("id", member_id).execute()

    return {
        "member_id": member_id,
        "user_id": user_id,
        "cv_id": cv_id,
        "batch_id": batch_id,
        "matches_stored": stored,
        "whatsapp_sent": whatsapp_sent,
    }


async def onboard_cohort_batch(
    supabase: Client,
    *,
    cohort_id: str,
    institution_id: str,
    institution_name: str,
    limit: int = 100,
) -> dict[str, Any]:
    """Process up to `limit` pending members in a cohort."""
    pending = (
        supabase.table("cohort_members")
        .select("id")
        .eq("cohort_id", cohort_id)
        .is_("onboarding_whatsapp_sent_at", "null")
        .limit(limit)
        .execute()
    )
    ids = [str(r["id"]) for r in (pending.data or [])]
    results: list[dict[str, Any]] = []
    errors: list[str] = []

    for mid in ids:
        try:
            result = await onboard_cohort_member(
                supabase,
                member_id=mid,
                institution_id=institution_id,
                institution_name=institution_name,
            )
            results.append(result)
        except Exception as exc:
            errors.append(f"{mid}: {exc}")
            logger.warning("cohort onboard failed member=%s: %s", mid, exc)

    return {
        "processed": len(results),
        "errors": errors,
        "results": results,
    }
