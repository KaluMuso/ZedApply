"""F6: inbound CV intake for the WhatsApp/email-first flow.

n8n watches a dedicated inbox (and, as a fast-follow, inbound WhatsApp
documents), then forwards the CV file here with the sender's phone/email.
We resolve the matching *existing* user, run the ingest pipeline, and fire
the immediate "your matches are in" WhatsApp congratulations.

Auth is the shared service credential (admin Bearer JWT or INGEST_API_KEY /
X-INGEST-API-KEY header) — same as the n8n scraper ingest path.

NOTE (deliberate v1 limitation): unknown senders are NOT auto-registered.
Creating an account from an unverified inbound message touches the phone
UNIQUE constraint + OTP cooldown invariants and is an abuse surface, so it
needs an explicit product decision. For now we return status
`not_registered` so n8n can reply with a sign-up link.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel

from app.core.deps import get_supabase, require_admin_or_ingest_key
from app.services.cv_ingest import ingest_cv_file
from app.services.match_congrats import send_first_match_congrats
from app.services.whatsapp import send_cv_received_ack

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/intake", tags=["Intake"])


class IntakeCvResponse(BaseModel):
    status: str
    cv_id: Optional[str] = None
    parsed_skills: list[str] = []
    matches_found: int = 0
    congrats_sent: bool = False
    ack_sent: bool = False


def normalize_zm_phone(raw: str | None) -> str:
    """Best-effort normalise a Zambian number to +260XXXXXXXXX (E.164).

    Returns "" when the input can't be coerced to a 9-digit subscriber
    number. WAHA/users expect the +260 country-code form (invariant).
    """
    if not raw:
        return ""
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("260"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 9:
        return ""
    return f"+260{digits}"


def _find_user_by_contact(supabase, *, phone: str, email: str | None) -> dict | None:
    """Resolve an existing user by phone (preferred) or email."""
    if phone:
        res = (
            supabase.table("users")
            .select("id, full_name, phone, whatsapp_number, whatsapp_verified, email")
            .eq("phone", phone)
            .limit(1)
            .execute()
        )
        if res.data:
            return res.data[0]
    if email:
        res = (
            supabase.table("users")
            .select("id, full_name, phone, whatsapp_number, whatsapp_verified, email")
            .eq("email", email.strip().lower())
            .limit(1)
            .execute()
        )
        if res.data:
            return res.data[0]
    return None


@router.post("/cv", response_model=IntakeCvResponse)
async def intake_cv(
    file: UploadFile = File(...),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    send_ack: bool = Form(True),
    _auth: dict = Depends(require_admin_or_ingest_key),
    supabase=Depends(get_supabase),
):
    """Accept a CV forwarded by n8n and run the intake pipeline for an
    existing user identified by phone/email."""
    norm_phone = normalize_zm_phone(phone)
    if not norm_phone and not (email and email.strip()):
        return IntakeCvResponse(status="no_contact")

    user = _find_user_by_contact(supabase, phone=norm_phone, email=email)
    if not user:
        return IntakeCvResponse(status="not_registered")

    user_id = str(user["id"])
    # Reply on the number they messaged us from when available, else their
    # on-file WhatsApp/phone.
    reply_phone = norm_phone or (user.get("whatsapp_number") or user.get("phone") or "").strip()

    ack_sent = False
    if send_ack and reply_phone:
        try:
            await send_cv_received_ack(reply_phone, user.get("full_name"))
            ack_sent = True
        except Exception:
            logger.warning("intake ack send failed user=%s", user_id, exc_info=True)

    file_bytes = await file.read()
    result = await ingest_cv_file(
        user_id=user_id,
        file_bytes=file_bytes,
        content_type=file.content_type or "",
        filename=file.filename,
        supabase=supabase,
    )

    status = result.get("status")
    if status != "matched":
        return IntakeCvResponse(status=status or "failed", ack_sent=ack_sent)

    top_matches = result.get("top_matches") or []
    congrats_sent = False
    if top_matches:
        # The sender messaged us their CV — consent to reply is implicit, so
        # force past the verified-WhatsApp gate and reply to that number.
        congrats_sent = await send_first_match_congrats(
            user_id,
            top_matches,
            supabase,
            user_row={**user, "phone": reply_phone},
            force=True,
        )

    return IntakeCvResponse(
        status="matched",
        cv_id=result.get("cv_id"),
        parsed_skills=result.get("parsed_skills") or [],
        matches_found=len(top_matches),
        congrats_sent=congrats_sent,
        ack_sent=ack_sent,
    )
