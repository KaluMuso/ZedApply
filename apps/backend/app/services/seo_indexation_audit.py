"""Sitemap crawl + orphan detection for SEO indexation monitoring."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

import httpx

from app.schemas.seo_gsc import GscHealthResponse, IndexationAuditResponse, IndexationOrphan
from app.services.gsc_client import (
    GscConfig,
    fetch_search_analytics_by_page,
    fetch_sitemap_stats,
    gsc_configured,
    list_verified_sites,
)

logger = logging.getLogger(__name__)

SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
LOC_RE = re.compile(r"<loc>([^<]+)</loc>")

# Footer + high-priority internal links (paths only). Mirrors the real
# footer (components/Footer.tsx Explore column) plus the canonical hub set —
# updated 2026-07-04 when the SEO hub variants were consolidated.
FOOTER_SEO_PATHS = {
    "/jobs/location/lusaka",
    "/jobs/location/kitwe",
    "/jobs/zambia/ngo-jobs-zambia",
    "/jobs/zambia/mining-jobs-zambia",
    "/jobs/zambia/graduate-jobs-zambia",
    "/jobs/industry/ngo",
    "/jobs/industry/mining",
    "/jobs/experience/remote",
    "/opportunities/new-jobs-today",
    "/opportunities/closing-this-week",
    "/internships",
    "/jobs",
    "/tenders",
}

SITEMAP_ENDPOINTS = (
    "/sitemap/hubs.xml",
    "/sitemap/jobs.xml",
    "/sitemap/companies.xml",
    "/sitemap/tenders.xml",
    "/sitemap/internships.xml",
)


def _public_origin(site_url: str) -> str:
    return site_url.rstrip("/")


async def fetch_sitemap_paths(origin: str, sitemap_path: str) -> list[str]:
    url = f"{origin}{sitemap_path}"
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
        text = response.text

    paths: list[str] = []
    for match in LOC_RE.finditer(text):
        loc = match.group(1).strip()
        if loc.startswith(origin):
            paths.append(loc[len(origin) :] or "/")
        elif loc.startswith("/"):
            paths.append(loc)
    return paths


async def probe_http_status(origin: str, path: str) -> int | None:
    url = f"{origin}{path}"
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.head(url)
            if response.status_code in {405, 501}:
                response = await client.get(url)
            return response.status_code
    except httpx.HTTPError:
        logger.warning("probe_http_status failed for %s", path, exc_info=True)
        return None


async def build_gsc_health(
    *,
    service_account_json: str,
    site_url: str,
) -> GscHealthResponse:
    if not gsc_configured(service_account_json, site_url):
        return GscHealthResponse(
            configured=False,
            site_url=site_url,
            status="not_configured",
            message=(
                "Set GSC_SERVICE_ACCOUNT_JSON and GSC_SITE_URL on the backend. "
                "Add the service account email as a user in Search Console."
            ),
        )

    config = GscConfig(service_account_json=service_account_json, site_url=site_url)
    try:
        sites = await list_verified_sites(service_account_json)
        if site_url not in sites:
            return GscHealthResponse(
                configured=True,
                site_url=site_url,
                status="degraded",
                message=(
                    f"Service account is authenticated but {site_url!r} is not in "
                    f"verified sites: {', '.join(sites) or '(none)'}"
                ),
                verified_sites=sites,
            )
        sitemaps = await fetch_sitemap_stats(config)
        return GscHealthResponse(
            configured=True,
            site_url=site_url,
            status="ok",
            message="GSC API reachable",
            verified_sites=sites,
            sitemaps=sitemaps,
        )
    except Exception as exc:
        logger.warning("build_gsc_health failed", exc_info=True)
        return GscHealthResponse(
            configured=True,
            site_url=site_url,
            status="error",
            message=str(exc)[:500],
        )


async def run_indexation_audit(
    *,
    service_account_json: str,
    site_url: str,
    sample_http_check: int = 15,
) -> IndexationAuditResponse:
    origin = _public_origin(site_url)
    audited_at = datetime.now(timezone.utc).isoformat()
    errors: list[str] = []
    hub_paths: list[str] = []
    sitemap_unreachable: list[str] = []

    for endpoint in SITEMAP_ENDPOINTS:
        try:
            paths = await fetch_sitemap_paths(origin, endpoint)
            if endpoint == "/sitemap/hubs.xml":
                hub_paths = paths
        except Exception as exc:
            msg = f"{endpoint}: {exc}"
            errors.append(msg)
            sitemap_unreachable.append(endpoint)
            logger.warning("sitemap fetch failed: %s", msg)

    impressions_by_path: dict[str, int] = {}
    totals: dict[str, object] = {}
    gsc_ok = gsc_configured(service_account_json, site_url)
    if gsc_ok:
        try:
            config = GscConfig(service_account_json=service_account_json, site_url=site_url)
            impressions_by_path, totals = await fetch_search_analytics_by_page(config)
        except Exception as exc:
            errors.append(f"GSC analytics: {exc}")
            logger.warning("GSC analytics failed", exc_info=True)

    orphans: list[IndexationOrphan] = []
    unlinked_hub_count = 0
    for path in hub_paths:
        if path not in FOOTER_SEO_PATHS:
            unlinked_hub_count += 1

        impressions = impressions_by_path.get(path)
        if gsc_ok and impressions is not None and impressions == 0:
            orphans.append(
                IndexationOrphan(
                    path=path,
                    reason="zero_impressions_28d",
                    impressions_28d=0,
                )
            )

    for path in hub_paths[:sample_http_check]:
        status = await probe_http_status(origin, path)
        if status is not None and status >= 400:
            orphans.append(
                IndexationOrphan(
                    path=path,
                    reason=f"http_{status}",
                    http_status=status,
                )
            )

    deduped: dict[str, IndexationOrphan] = {}
    for orphan in orphans:
        existing = deduped.get(orphan.path)
        if existing is None or orphan.reason.startswith("http_"):
            deduped[orphan.path] = orphan

    return IndexationAuditResponse(
        site_url=site_url,
        audited_at=audited_at,
        gsc_configured=gsc_ok,
        sitemap_hub_count=len(hub_paths),
        footer_linked_count=len(FOOTER_SEO_PATHS),
        unlinked_hub_count=unlinked_hub_count,
        impressions_total_28d=totals.get("impressions"),  # type: ignore[arg-type]
        clicks_total_28d=totals.get("clicks"),  # type: ignore[arg-type]
        pages_with_impressions=totals.get("pages_with_impressions"),  # type: ignore[arg-type]
        orphans=sorted(deduped.values(), key=lambda item: item.path)[:100],
        sitemap_unreachable=sitemap_unreachable,
        errors=errors,
    )


def snapshot_from_audit(
    audit: IndexationAuditResponse,
    *,
    configured: bool,
    sitemap_stats: list[dict],
    coverage: dict,
) -> dict:
    zero_impression_orphans = [
        orphan.path
        for orphan in audit.orphans
        if orphan.reason == "zero_impressions_28d"
    ]
    return {
        "site_url": audit.site_url,
        "configured": configured,
        "impressions": audit.impressions_total_28d,
        "clicks": audit.clicks_total_28d,
        "ctr": coverage.get("ctr"),
        "position": coverage.get("position"),
        "indexed_pages": audit.pages_with_impressions,
        "sitemap_urls": audit.sitemap_hub_count,
        "orphan_count": len(zero_impression_orphans) or len(audit.orphans),
        "sitemap_stats": sitemap_stats,
        "orphan_paths": [orphan.model_dump() for orphan in audit.orphans[:100]],
        "coverage": coverage,
        "errors": audit.errors,
    }
