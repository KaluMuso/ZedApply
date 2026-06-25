"""Google Search Console API client (service account, read-only)."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

import httpx

logger = logging.getLogger(__name__)

GSC_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
SEARCH_ANALYTICS_URL = (
    "https://www.googleapis.com/webmasters/v3/sites/{site_url}/searchAnalytics/query"
)
SITEMAPS_URL = "https://www.googleapis.com/webmasters/v3/sites/{site_url}/sitemaps"
SITES_URL = "https://www.googleapis.com/webmasters/v3/sites"


@dataclass
class GscConfig:
    service_account_json: str
    site_url: str


def gsc_configured(service_account_json: str, site_url: str) -> bool:
    return bool(service_account_json.strip() and site_url.strip())


def _load_access_token(service_account_json: str) -> str:
    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
    except ImportError as exc:
        raise RuntimeError(
            "google-auth is required for GSC monitoring. "
            "Install google-auth>=2.29.0 on the backend image."
        ) from exc

    info = json.loads(service_account_json)
    credentials = service_account.Credentials.from_service_account_info(
        info,
        scopes=[GSC_SCOPE],
    )
    credentials.refresh(Request())
    if not credentials.token:
        raise RuntimeError("GSC service account failed to obtain access token")
    return credentials.token


def _site_path(site_url: str) -> str:
    return quote(site_url, safe="")


async def _gsc_request(
    method: str,
    url: str,
    token: str,
    *,
    json_body: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.request(method, url, headers=headers, json=json_body)
        if response.status_code >= 400:
            detail = response.text[:500]
            raise RuntimeError(f"GSC API {response.status_code}: {detail}")
        if not response.content:
            return {}
        return response.json()


async def list_verified_sites(service_account_json: str) -> list[str]:
    token = _load_access_token(service_account_json)
    payload = await _gsc_request("GET", SITES_URL, token)
    entries = payload.get("siteEntry") or []
    return [str(item.get("siteUrl", "")) for item in entries if item.get("siteUrl")]


async def fetch_sitemap_stats(config: GscConfig) -> list[dict[str, Any]]:
    token = _load_access_token(config.service_account_json)
    url = SITEMAPS_URL.format(site_url=_site_path(config.site_url))
    payload = await _gsc_request("GET", url, token)
    rows: list[dict[str, Any]] = []
    for item in payload.get("sitemap") or []:
        contents = item.get("contents") or []
        submitted = sum(int(c.get("submitted", 0) or 0) for c in contents)
        indexed = sum(int(c.get("indexed", 0) or 0) for c in contents)
        rows.append(
            {
                "path": str(item.get("path", "")),
                "type": item.get("type"),
                "submitted": submitted,
                "indexed": indexed,
                "warnings": int(item.get("warnings", 0) or 0),
                "errors": int(item.get("errors", 0) or 0),
                "last_downloaded": item.get("lastDownloaded"),
            }
        )
    return rows


async def fetch_search_analytics_by_page(
    config: GscConfig,
    *,
    days: int = 28,
    row_limit: int = 25000,
) -> tuple[dict[str, int], dict[str, Any]]:
    """Return impressions by page path and aggregate totals."""
    token = _load_access_token(config.service_account_json)
    end = date.today() - timedelta(days=3)
    start = end - timedelta(days=max(days, 1) - 1)
    url = SEARCH_ANALYTICS_URL.format(site_url=_site_path(config.site_url))
    body = {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "dimensions": ["page"],
        "rowLimit": row_limit,
    }
    payload = await _gsc_request("POST", url, token, json_body=body)
    impressions_by_path: dict[str, int] = {}
    clicks_total = 0
    impressions_total = 0
    position_weighted = 0.0

    for row in payload.get("rows") or []:
        keys = row.get("keys") or []
        if not keys:
            continue
        page_url = str(keys[0])
        path = _url_to_path(page_url)
        impressions = int(row.get("impressions", 0) or 0)
        clicks = int(row.get("clicks", 0) or 0)
        position = float(row.get("position", 0) or 0)
        impressions_by_path[path] = impressions_by_path.get(path, 0) + impressions
        impressions_total += impressions
        clicks_total += clicks
        position_weighted += position * max(impressions, 1)

    avg_position = (
        position_weighted / impressions_total if impressions_total > 0 else None
    )
    totals = {
        "impressions": impressions_total,
        "clicks": clicks_total,
        "ctr": (clicks_total / impressions_total) if impressions_total else 0.0,
        "position": avg_position,
        "pages_with_impressions": len(
            [value for value in impressions_by_path.values() if value > 0]
        ),
    }
    return impressions_by_path, totals


def _url_to_path(url: str) -> str:
    if "://" not in url:
        return url if url.startswith("/") else f"/{url}"
    from urllib.parse import urlparse

    parsed = urlparse(url)
    return parsed.path or "/"
