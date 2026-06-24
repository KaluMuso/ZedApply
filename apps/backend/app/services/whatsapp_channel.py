"""WAHA WhatsApp Channel publishing (@newsletter)."""
from __future__ import annotations

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def normalize_channel_chat_id(channel_id: str) -> str:
    """Ensure chatId ends with @newsletter."""
    raw = (channel_id or "").strip()
    if not raw:
        return ""
    if raw.endswith("@newsletter"):
        return raw
    return f"{raw}@newsletter"


async def send_whatsapp_channel_message(channel_id: str, text: str) -> dict:
    """Publish text to a WhatsApp Channel via WAHA sendText."""
    settings = get_settings()
    chat_id = normalize_channel_chat_id(channel_id)
    if not chat_id:
        raise ValueError("whatsapp_publish_channel_id not configured")
    if not settings.waha_api_url:
        raise ValueError("WAHA_API_URL not configured")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.waha_api_url.rstrip('/')}/api/sendText",
            json={
                "chatId": chat_id,
                "text": text,
                "session": settings.waha_session_name or "default",
            },
            headers={"X-Api-Key": settings.waha_api_key},
            timeout=15.0,
        )
        response.raise_for_status()
        return response.json()


async def list_owned_channels() -> list[dict]:
    """List channels where session user is OWNER/ADMIN (WAHA GET /channels)."""
    settings = get_settings()
    if not settings.waha_api_url:
        return []
    session = settings.waha_session_name or "default"
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{settings.waha_api_url.rstrip('/')}/api/{session}/channels",
            params={"role": "OWNER"},
            headers={"X-Api-Key": settings.waha_api_key},
            timeout=15.0,
        )
        if response.status_code >= 400:
            logger.warning("list_owned_channels HTTP %s", response.status_code)
            return []
        data = response.json()
        return data if isinstance(data, list) else []
