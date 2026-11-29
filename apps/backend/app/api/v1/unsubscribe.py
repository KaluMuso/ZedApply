"""Public unsubscribe endpoint linked from every non-transactional email."""
from __future__ import annotations

from html import escape

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse

from app.core.config import get_settings
from app.core.deps import get_supabase
from app.services.unsubscribe import page, parse_token, set_preference

router = APIRouter(prefix="/unsubscribe", tags=["Unsubscribe"])

_LABEL = {"email": "emails", "whatsapp": "WhatsApp messages"}


def _invalid() -> HTMLResponse:
    return HTMLResponse(
        page("Link not valid", "<p>This unsubscribe link is invalid. "
             "You can change notifications in your ZedApply settings.</p>"),
        status_code=400,
    )


@router.get("", response_class=HTMLResponse)
def unsubscribe_confirm(token: str = Query(..., min_length=10, max_length=300)):
    """Confirmation page. GET never changes anything (mail scanners prefetch links)."""
    parsed = parse_token(token)
    if not parsed:
        return _invalid()
    label = _LABEL[parsed[1]]
    return HTMLResponse(
        page(
            "Unsubscribe",
            f"<p>Stop receiving ZedApply marketing and digest {label}?</p>"
            f"<form method='post' action='?token={escape(token, quote=True)}'>"
            "<button type='submit' style='padding:10px 18px'>Unsubscribe</button></form>"
            "<p style='font-size:13px;color:#666'>Account and payment messages "
            "(sign-in codes, receipts) are not affected.</p>",
        )
    )


@router.post("", response_class=HTMLResponse)
def unsubscribe_apply(
    token: str = Query(..., min_length=10, max_length=300),
    supabase=Depends(get_supabase),
):
    """Apply the opt-out. Also the RFC 8058 one-click target (POST, no auth)."""
    parsed = parse_token(token)
    if not parsed:
        return _invalid()
    user_id, category = parsed
    if not set_preference(supabase, user_id, category, enabled=False):
        return _invalid()
    app_url = escape(get_settings().app_url, quote=True)
    return HTMLResponse(
        page(
            "You are unsubscribed",
            f"<p>You will no longer receive ZedApply {_LABEL[category]}.</p>"
            f"<p><a href='{app_url}/settings'>Manage notifications</a></p>",
        )
    )
