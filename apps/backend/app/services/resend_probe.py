"""Resend send-probe: one test email to delivered@resend.dev.

Works with a Sending-access-only API key (no domains.list / Full access needed).
"""
from __future__ import annotations

from app.services.email_delivery import (
    EMAIL_PROVIDER_UNAVAILABLE,
    RESEND_API_KEY_INVALID,
    ResendHealthReport,
    classify_resend_error,
    from_address_domain,
)

RESEND_PROBE_RECIPIENT = "delivered@resend.dev"


def check_resend_send_probe(
    *,
    resend_api_key: str,
    resend_from_email: str,
) -> ResendHealthReport:
    """Send one test email to Resend's sink address; ok only if the API accepts it."""
    from_domain = from_address_domain(resend_from_email)
    if not resend_api_key:
        return ResendHealthReport(
            status="error",
            code=EMAIL_PROVIDER_UNAVAILABLE,
            message="RESEND_API_KEY is not set",
            api_key_configured=False,
            from_email=resend_from_email,
            from_domain=from_domain,
            domain_verified=None,
        )
    try:
        import resend

        resend.api_key = resend_api_key
        resend.Emails.send(
            {
                "from": resend_from_email,
                "to": [RESEND_PROBE_RECIPIENT],
                "subject": "ZedApply Resend health probe",
                "html": "<p>Automated probe. No action needed.</p>",
            }
        )
    except Exception as exc:
        code = classify_resend_error(exc)
        return ResendHealthReport(
            status="error",
            code=code,
            message=str(exc)[:300],
            api_key_configured=True,
            from_email=resend_from_email,
            from_domain=from_domain,
            domain_verified=False if code != RESEND_API_KEY_INVALID else None,
        )
    return ResendHealthReport(
        status="ok",
        code=None,
        message="Resend accepted the test email",
        api_key_configured=True,
        from_email=resend_from_email,
        from_domain=from_domain,
        domain_verified=None,
    )
