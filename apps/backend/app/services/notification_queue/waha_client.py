"""Single WAHA sendText entry point — only called by the queue dispatcher."""
from __future__ import annotations

import logging

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


def _raise_for_status(response: httpx.Response) -> None:
    """raise_for_status, but keep WAHA's response body in the message.

    WAHA's 422 body says *why* (session not WORKING, bad chatId, ...); the
    stock httpx message drops it, which hid the root cause in Sentry.
    """
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        body = (response.text or "").strip().replace("\n", " ")[:500]
        raise httpx.HTTPStatusError(
            f"{exc} | WAHA body: {body}" if body else str(exc),
            request=exc.request,
            response=exc.response,
        ) from exc


async def waha_send_text(
    *,
    chat_id: str,
    text: str,
    session: str | None = None,
    settings: Settings | None = None,
) -> dict:
    """POST /api/sendText to WAHA. No retries — queue layer owns retry policy."""
    cfg = settings or get_settings()
    if not cfg.waha_api_url:
        raise RuntimeError("WAHA_API_URL is not configured")

    session_name = session or cfg.waha_session_name or "default"
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{cfg.waha_api_url.rstrip('/')}/api/sendText",
            json={
                "chatId": chat_id,
                "text": text,
                "session": session_name,
                # WAHA Core can't send media to channels, so a job post is
                # delivered as text. Ask WhatsApp for a *high-quality* link
                # preview so the branded card (the linked page's og:image)
                # renders as the preview thumbnail instead of a bare text
                # card. Without linkPreviewHighQuality the NOWEB engine emits
                # the small text-only preview seen in the channel.
                "linkPreview": True,
                "linkPreviewHighQuality": True,
            },
            headers={"X-Api-Key": cfg.waha_api_key},
            timeout=20.0,
        )
        _raise_for_status(response)
        data = response.json()
        logger.debug("waha_send_text ok chat_id=%s", chat_id[:12])
        return data if isinstance(data, dict) else {"raw": data}


async def waha_send_image(
    *,
    chat_id: str,
    image_url: str,
    caption: str = "",
    session: str | None = None,
    settings: Settings | None = None,
) -> dict:
    """POST /api/sendImage to WAHA (image by URL + caption). No retries."""
    cfg = settings or get_settings()
    if not cfg.waha_api_url:
        raise RuntimeError("WAHA_API_URL is not configured")

    session_name = session or cfg.waha_session_name or "default"
    # A trailing '?' (supabase-py get_public_url quirk) trips WAHA's URL
    # validator -> 422; mimetype+filename are the documented file fields.
    clean_url = (image_url or "").rstrip("?")
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{cfg.waha_api_url.rstrip('/')}/api/sendImage",
            json={
                "chatId": chat_id,
                "file": {
                    "mimetype": "image/png",
                    "filename": "card.png",
                    "url": clean_url,
                },
                "caption": caption,
                "session": session_name,
            },
            headers={"X-Api-Key": cfg.waha_api_key},
            timeout=30.0,
        )
        _raise_for_status(response)
        data = response.json()
        logger.debug("waha_send_image ok chat_id=%s", chat_id[:12])
        return data if isinstance(data, dict) else {"raw": data}


async def waha_send_poll(
    *,
    chat_id: str,
    question: str,
    options: list[str],
    multiple_answers: bool = False,
    session: str | None = None,
    settings: Settings | None = None,
) -> dict:
    """POST /api/sendPoll to WAHA (engagement poll). No retries.

    WhatsApp polls allow 2..12 options — the caller (channel_polls) enforces
    that before we get here.
    """
    cfg = settings or get_settings()
    if not cfg.waha_api_url:
        raise RuntimeError("WAHA_API_URL is not configured")

    session_name = session or cfg.waha_session_name or "default"
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{cfg.waha_api_url.rstrip('/')}/api/sendPoll",
            json={
                "chatId": chat_id,
                "poll": {
                    "name": question,
                    "options": options,
                    "multipleAnswers": multiple_answers,
                },
                "session": session_name,
            },
            headers={"X-Api-Key": cfg.waha_api_key},
            timeout=20.0,
        )
        _raise_for_status(response)
        data = response.json()
        logger.debug("waha_send_poll ok chat_id=%s", chat_id[:12])
        return data if isinstance(data, dict) else {"raw": data}
