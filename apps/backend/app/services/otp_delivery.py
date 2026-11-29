"""OTP delivery: independent channels, automatic fallback, masked destinations."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.services.email import send_otp_email
from app.services.email_delivery import EmailDeliveryError
from app.services.whatsapp import ensure_session_started, send_whatsapp_otp

log = logging.getLogger(__name__)

EMAIL = "email"
WHATSAPP = "whatsapp"
# Total budget for WAHA session check + one automatic restart.
WAHA_RECOVERY_BUDGET_SECONDS = 20


def mask_email(email: str | None) -> str | None:
    """p*****a@gmail.com — never reveals the full address or its length."""
    if not email or "@" not in email:
        return None
    local, _, domain = email.rpartition("@")
    if not local:
        return None
    if len(local) == 1:
        return f"{local}*****@{domain}"
    return f"{local[0]}*****{local[-1]}@{domain}"


def mask_phone(phone: str | None) -> str | None:
    """+260******567 — keeps country code and last three digits."""
    if not phone or len(phone) < 8:
        return None
    return f"{phone[:4]}{'*' * (len(phone) - 7)}{phone[-3:]}"


class OTPDeliveryError(Exception):
    """Raised when every attempted channel failed. `failures` maps channel -> exception."""

    def __init__(self, failures: dict[str, Exception]):
        self.failures = failures
        super().__init__(
            "OTP delivery failed: "
            + ", ".join(f"{ch}={type(exc).__name__}" for ch, exc in failures.items())
        )


@dataclass
class OTPDeliveryResult:
    requested: str
    delivered: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    fallback_used: bool = False

    def masked_destinations(
        self, phone: str, email: str | None
    ) -> dict[str, str]:
        out: dict[str, str] = {}
        if EMAIL in self.delivered and (m := mask_email(email)):
            out[EMAIL] = m
        if WHATSAPP in self.delivered and (m := mask_phone(phone)):
            out[WHATSAPP] = m
        return out


async def _send_email_leg(email: str | None, code: str) -> None:
    if not email:
        raise ValueError("Email required for email OTP channel")
    await send_otp_email(email, code)


async def _send_whatsapp_leg(phone: str, code: str) -> None:
    settings = get_settings()
    session_ok = await ensure_session_started(
        settings.waha_session_name or "default",
        timeout_seconds=WAHA_RECOVERY_BUDGET_SECONDS,
    )
    if not session_ok:
        raise RuntimeError("WAHA session not WORKING")
    await asyncio.wait_for(
        send_whatsapp_otp(phone, code),
        timeout=settings.otp_whatsapp_timeout_seconds,
    )


async def _attempt(channel: str, phone: str, code: str, email: str | None) -> None:
    if channel == EMAIL:
        await _send_email_leg(email, code)
    else:
        await _send_whatsapp_leg(phone, code)


async def send_otp(
    *,
    phone: str,
    code: str,
    channel: str,
    email: str | None,
    allow_fallback: bool = True,
) -> OTPDeliveryResult:
    """Deliver an OTP. Succeeds if at least one channel delivered.

    - "both": email and WhatsApp are attempted concurrently and independently.
    - "email"/"whatsapp": on failure, the other channel is tried automatically
      when available (email on file / the account phone for WhatsApp).
    Raises OTPDeliveryError (with per-channel causes) only if nothing delivered.
    """
    if channel not in (EMAIL, WHATSAPP, "both"):
        raise ValueError(f"Unknown OTP channel: {channel}")

    result = OTPDeliveryResult(requested=channel)
    failures: dict[str, Exception] = {}
    first = [EMAIL, WHATSAPP] if channel == "both" else [channel]

    outcomes = await asyncio.gather(
        *(_attempt(ch, phone, code, email) for ch in first),
        return_exceptions=True,
    )
    for ch, outcome in zip(first, outcomes):
        if isinstance(outcome, BaseException):
            if not isinstance(outcome, Exception):
                raise outcome  # CancelledError etc. must propagate
            failures[ch] = outcome
            result.failed[ch] = _failure_code(outcome)
            log.warning("OTP %s leg failed for %s: %s", ch, phone, outcome)
        else:
            result.delivered.append(ch)

    if not result.delivered and allow_fallback and channel != "both":
        other = WHATSAPP if channel == EMAIL else EMAIL
        if other == EMAIL and not email:
            pass  # nothing to fall back to
        else:
            try:
                await _attempt(other, phone, code, email)
                result.delivered.append(other)
                result.fallback_used = True
                log.info(
                    "OTP fallback %s -> %s succeeded for %s", channel, other, phone
                )
            except Exception as exc:
                failures[other] = exc
                result.failed[other] = _failure_code(exc)
                log.warning("OTP fallback %s failed for %s: %s", other, phone, exc)

    if not result.delivered:
        raise OTPDeliveryError(failures)
    return result


def _failure_code(exc: Exception) -> str:
    if isinstance(exc, EmailDeliveryError):
        return exc.code
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return "timeout"
    return "unavailable"
