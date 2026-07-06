"""Facebook Page + Instagram publishing via the Meta Graph API.

Both are optional and best-effort — each returns ``False`` (never raises) when
not configured or on failure, so a Graph outage can't break channel publishing.

Facebook: POST /{page-id}/photos (with image url) or /{page-id}/feed (text).
Instagram: the two-step container flow — POST /{ig-id}/media (image_url +
caption) -> creation_id, then POST /{ig-id}/media_publish. IG *requires* a
publicly reachable image URL, which the social-cards Supabase bucket provides.
"""
from __future__ import annotations

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_GRAPH = "https://graph.facebook.com"

# Last Graph API error text per channel — channel_publisher persists this into
# channel_publish_log.error_message so failures are diagnosable from the DB
# (previously the log only ever said "graph_failed").
_LAST_ERROR: dict[str, str] = {}


def get_last_graph_error(channel: str) -> str | None:
    return _LAST_ERROR.get(channel)


def _record_error(channel: str, detail: str) -> None:
    _LAST_ERROR[channel] = detail[:300]


def facebook_enabled() -> bool:
    s = get_settings()
    return bool(
        s.social_graph_enabled
        and s.facebook_page_id.strip()
        and s.facebook_page_access_token.strip()
    )


def instagram_enabled() -> bool:
    s = get_settings()
    return bool(
        s.social_graph_enabled
        and s.instagram_business_id.strip()
        and s.facebook_page_access_token.strip()
    )


def social_graph_status() -> dict:
    s = get_settings()
    return {
        "provider": "meta_graph",
        "enabled": facebook_enabled() or instagram_enabled(),
        "configured_keys": {
            "FACEBOOK_PAGE_ID": bool(s.facebook_page_id.strip()),
            "FACEBOOK_PAGE_ACCESS_TOKEN": bool(s.facebook_page_access_token.strip()),
            "INSTAGRAM_BUSINESS_ID": bool(s.instagram_business_id.strip()),
        },
    }


async def publish_to_facebook_page(text: str, image_url: str | None = None) -> bool:
    if not facebook_enabled():
        return False
    s = get_settings()
    base = f"{_GRAPH}/{s.graph_api_version}/{s.facebook_page_id}"
    token = s.facebook_page_access_token
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if image_url:
                resp = await client.post(
                    f"{base}/photos",
                    data={"url": image_url, "caption": text, "access_token": token},
                )
            else:
                resp = await client.post(
                    f"{base}/feed",
                    data={"message": text, "access_token": token},
                )
        if resp.status_code >= 400:
            logger.warning("facebook publish failed: %s", resp.text[:300])
            _record_error("facebook_page", f"HTTP {resp.status_code}: {resp.text}")
            return False
        _LAST_ERROR.pop("facebook_page", None)
        return True
    except Exception as exc:
        logger.warning("facebook publish error", exc_info=True)
        _record_error("facebook_page", str(exc))
        return False


async def publish_to_instagram(image_url: str, caption: str) -> bool:
    if not instagram_enabled() or not image_url:
        return False
    s = get_settings()
    base = f"{_GRAPH}/{s.graph_api_version}/{s.instagram_business_id}"
    token = s.facebook_page_access_token
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            create = await client.post(
                f"{base}/media",
                data={"image_url": image_url, "caption": caption, "access_token": token},
            )
            if create.status_code >= 400:
                logger.warning("ig media create failed: %s", create.text[:300])
                _record_error("instagram", f"media create HTTP {create.status_code}: {create.text}")
                return False
            creation_id = create.json().get("id")
            if not creation_id:
                _record_error("instagram", "media create returned no creation id")
                return False
            publish = await client.post(
                f"{base}/media_publish",
                data={"creation_id": creation_id, "access_token": token},
            )
        if publish.status_code >= 400:
            logger.warning("ig media publish failed: %s", publish.text[:300])
            _record_error("instagram", f"media_publish HTTP {publish.status_code}: {publish.text}")
            return False
        _LAST_ERROR.pop("instagram", None)
        return True
    except Exception as exc:
        logger.warning("instagram publish error", exc_info=True)
        _record_error("instagram", str(exc))
        return False
