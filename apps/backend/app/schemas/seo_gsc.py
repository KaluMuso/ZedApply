"""Pydantic schemas for SEO / GSC monitoring admin endpoints."""
from __future__ import annotations

from pydantic import BaseModel, Field


class GscSitemapStat(BaseModel):
    path: str
    type: str | None = None
    submitted: int | None = None
    indexed: int | None = None
    warnings: int | None = None
    errors: int | None = None
    last_downloaded: str | None = None


class GscHealthResponse(BaseModel):
    configured: bool
    site_url: str
    status: str = Field(description="ok | degraded | error | not_configured")
    message: str
    verified_sites: list[str] = Field(default_factory=list)
    sitemaps: list[GscSitemapStat] = Field(default_factory=list)


class IndexationOrphan(BaseModel):
    path: str
    reason: str
    impressions_28d: int | None = None
    http_status: int | None = None


class IndexationAuditResponse(BaseModel):
    site_url: str
    audited_at: str
    gsc_configured: bool
    sitemap_hub_count: int
    footer_linked_count: int
    unlinked_hub_count: int = 0
    impressions_total_28d: int | None = None
    clicks_total_28d: int | None = None
    pages_with_impressions: int | None = None
    orphans: list[IndexationOrphan] = Field(default_factory=list)
    sitemap_unreachable: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class GscSnapshotResponse(BaseModel):
    id: str
    captured_at: str
    site_url: str
    configured: bool
    impressions: int | None = None
    clicks: int | None = None
    orphan_count: int
    coverage: dict


class GscSnapshotListResponse(BaseModel):
    snapshots: list[GscSnapshotResponse] = Field(default_factory=list)
