"""Tenders routes — list, matches, detail, and ingest.

Route order matters: literal paths (/matches, /ingest) MUST be declared
before the parametric /{tender_id} so FastAPI doesn't capture them as
an id lookup.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import (
    get_current_user,
    get_current_user_id,
    get_supabase,
    require_admin_api_key_or_superadmin,
)
from app.services.embedding import generate_embedding
from app.schemas.tenders import (
    TenderAuthenticityStatus,
    TenderIngestErrorItem,
    TenderIngestRequest,
    TenderIngestResponse,
    TenderListItem,
    TenderListResponse,
    TenderPublicPreview,
    TenderResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tenders", tags=["Tenders"])

# Similarity floor for the match_tenders RPC. Lower → more recall,
# higher → more precision. Extracted from the hardcoded 0.40 so we can
# A/B as the corpus grows. Will move to Settings once we have a few
# weeks of telemetry on what users actually click through.
_TENDER_MATCH_SIMILARITY_FLOOR = 0.40

# Cap on how many matched tenders the RPC returns. Frontend dashboard
# is paginated so a higher number doesn't hurt UX; 25 was clipping
# legitimate matches for users with broad industry_tags.
_TENDER_MATCH_COUNT_CAP = 50

# Columns selected for the lightweight list view. Sensitive fields
# (contact_*, document_urls, scope_of_work, requirements, description)
# are deliberately excluded — those come from GET /tenders/{id} after
# tier gating, not from the list.
_TENDER_LIST_COLUMNS = (
    "id, title, procuring_entity, procuring_entity_verified, category, "
    "sector, tender_type, funding_source, reference_number, province, "
    "closing_date, opening_date, pre_bid_meeting_at, "
    "estimated_value_min_ngwee, estimated_value_max_ngwee, "
    "bid_security_amount_ngwee, bid_security_currency, document_fee_ngwee, "
    "authenticity_status, is_active, requires_zaqa, created_at"
)

# Hard cap on page size to prevent unbounded reads.
_TENDER_LIST_MAX_LIMIT = 100

# Maximum closing-window filter — anything more than this is almost
# certainly user error (e.g., they want all open tenders, not "closing
# in 9999 days"). Frontend should treat None as "no limit".
_TENDER_CLOSING_WINDOW_MAX_DAYS = 365


def _is_paid_tier(user: dict | None) -> bool:
    """Anything other than free counts as a paying tender-tier user.

    For now this mirrors the matches/notification tier model. We'll
    swap to a tender-product tier_config lookup once tender pricing
    rows ship in a follow-up migration (see PR N2).
    """
    if not user:
        return False
    tier = (user.get("subscription_tier") or "free").strip().lower()
    return tier != "free"


def _fetch_tier_fields(supabase: Client, user_id: str) -> dict:
    """Fetch subscription_tier (+ expiry) for tier gating.

    get_current_user() only selects id/phone/role, so reading
    subscription_tier off that dict silently gated EVERY user as free.
    Mirrors app/services/matching.py expiry semantics: an expired
    subscription counts as free.
    """
    try:
        res = (
            supabase.table("users")
            .select("subscription_tier, subscription_expires_at")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
    except Exception:
        logger.exception("tier lookup failed for user=%s", user_id)
        return {}
    row = (res.data or [{}])[0] or {}
    expires_raw = row.get("subscription_expires_at")
    if expires_raw:
        try:
            expires = datetime.fromisoformat(str(expires_raw).replace("Z", "+00:00"))
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires <= datetime.now(timezone.utc):
                return {"subscription_tier": "free"}
        except ValueError:
            pass
    return row


# ── List ────────────────────────────────────────────────────────────────────

@router.get("", response_model=TenderListResponse)
async def list_tenders(
    sector: str | None = Query(None, description="Exact sector match (Construction, ICT, Health, …)."),
    tender_type: str | None = Query(None, description="Open, Selective, RFP, …"),
    province: str | None = Query(None, description="Exact Zambian province match."),
    authenticity_status: TenderAuthenticityStatus | None = Query(
        None,
        description=(
            "Filter by verification state. RLS already hides "
            "suspicious/fraudulent from non-admins, so the practical "
            "useful values for public clients are 'verified' and "
            "'unverified'."
        ),
    ),
    closing_within_days: int | None = Query(
        None,
        ge=1,
        le=_TENDER_CLOSING_WINDOW_MAX_DAYS,
        description="Only tenders closing within this many days from now.",
    ),
    q: str | None = Query(
        None,
        max_length=200,
        description="Free-text search across title + procuring_entity (ILIKE).",
    ),
    include_inactive: bool = Query(
        False, description="Admin-only knob; non-admins always see active-only."
    ),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=_TENDER_LIST_MAX_LIMIT),
    supabase: Client = Depends(get_supabase),
) -> TenderListResponse:
    """Public tender browse endpoint. No auth required."""
    query = (
        supabase.table("tenders")
        .select(_TENDER_LIST_COLUMNS, count="estimated")
        # The backend talks to PostgREST with the service_role key, which
        # BYPASSES the RLS policy from migration 124 — suspicious/fraudulent
        # rows must be excluded here explicitly (mirrors /tenders/sitemap).
        .not_.in_("authenticity_status", ["suspicious", "fraudulent"])
    )
    if not include_inactive:
        query = query.eq("is_active", True)
    if sector:
        query = query.eq("sector", sector)
    if tender_type:
        query = query.eq("tender_type", tender_type)
    if province:
        query = query.eq("province", province)
    if authenticity_status:
        query = query.eq("authenticity_status", authenticity_status)
    if closing_within_days is not None:
        horizon = datetime.now(timezone.utc) + timedelta(days=closing_within_days)
        query = query.lte("closing_date", horizon.isoformat())
        # Also drop tenders that have already closed — pointless to show.
        query = query.gte("closing_date", datetime.now(timezone.utc).isoformat())
    if q:
        # ILIKE via PostgREST `or` filter. Using `*` wildcards.
        needle = q.replace("%", "").replace("*", "").strip()
        if needle:
            pattern = f"%{needle}%"
            query = query.or_(
                f"title.ilike.{pattern},procuring_entity.ilike.{pattern}"
            )

    query = query.order("closing_date", desc=False).range(offset, offset + limit - 1)

    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("tenders list query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tender list is temporarily unavailable.",
        ) from exc

    rows = res.data or []
    total: int | None = None
    if hasattr(res, "count"):
        total = res.count if isinstance(res.count, int) else None

    items = [TenderListItem(**row) for row in rows]
    next_offset = offset + limit if len(rows) == limit else None
    return TenderListResponse(items=items, next_offset=next_offset, total=total)


# ── Matches (literal path — MUST come before /{tender_id}) ──────────────────

@router.get("/matches")
async def get_tender_matches(
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> list[dict]:
    """Calculate and return AI-matched procurement opportunities for the user's business profile."""
    # 1. Fetch user's business profile
    try:
        profile_res = (
            supabase.table("business_profiles")
            .select("*")
            .eq("id", current_user_id)
            .execute()
        )
    except Exception as exc:
        logger.exception("Failed to query business profile for user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error retrieving business profile.",
        ) from exc

    if not profile_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business profile not found. Complete your profile setup to fetch matches.",
        )

    profile = profile_res.data[0]

    # 2. Build semantic text context to embed.
    # PR R: use .get() with defaults for ALL profile fields so a partial
    # business_profile row (missing company_name etc. via direct insert or
    # future setup-wizard step) doesn't 500 with a KeyError.
    company_name = profile.get("company_name") or "Unnamed company"
    bio = profile.get("company_bio") or ""
    tags = ", ".join(profile.get("industry_tags") or [])
    embed_text = f"Company: {company_name}. Description: {bio}. Industries: {tags}."

    # 3. Generate embedding vector via gemini-embedding-001 (768 dimensions)
    try:
        query_embedding = await generate_embedding(embed_text, supabase=supabase)
    except Exception as e:
        logger.exception("Failed to generate match embedding for user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to generate match embedding.",
        ) from e

    # 4. Invoke PostgreSQL RPC
    try:
        rpc_res = supabase.rpc(
            "match_tenders",
            {
                "p_query_embedding": query_embedding,
                "p_match_threshold": _TENDER_MATCH_SIMILARITY_FLOOR,
                "p_match_count": _TENDER_MATCH_COUNT_CAP,
                "p_industry_tags": profile.get("industry_tags") or [],
                "p_provinces": profile.get("operating_provinces") or [],
            },
        ).execute()
    except Exception as exc:
        logger.exception("match_tenders RPC failed for user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tender matching is temporarily unavailable.",
        ) from exc

    # Return matches, falling back to empty list if none
    return rpc_res.data or []


# ── Ingest (literal path — also before /{tender_id}) ────────────────────────

@router.post("/ingest", response_model=TenderIngestResponse)
async def ingest_tenders(
    body: TenderIngestRequest,
    supabase: Client = Depends(get_supabase),
    # Require admin/service API key or superadmin role
    _auth=Depends(require_admin_api_key_or_superadmin),
) -> TenderIngestResponse:
    """Bulk-ingest tenders from n8n scraper.

    Auth: X-INGEST-API-KEY / ADMIN_API_KEY header.
    Returns details on ingested, duplicates, and errors.
    """
    ingested = 0
    duplicates = 0
    errors: list[TenderIngestErrorItem] = []

    for idx, raw_tender in enumerate(body.tenders):
        try:
            # 1. Deduplicate by procuring_entity, title, and closing_date
            closing_str = raw_tender.closing_date.isoformat()

            existing = (
                supabase.table("tenders")
                .select("id")
                .eq("procuring_entity", raw_tender.procuring_entity)
                .eq("title", raw_tender.title)
                .eq("closing_date", closing_str)
                .execute()
            )

            if existing.data:
                duplicates += 1
                continue

            # 2. Insert tender metadata
            insert_data = {
                "procuring_entity": raw_tender.procuring_entity,
                "title": raw_tender.title,
                "category": raw_tender.category,
                "description": raw_tender.description,
                "requirements": raw_tender.requirements,
                "closing_date": closing_str,
                "province": raw_tender.province,
                "source_url": raw_tender.source_url,
            }

            res = supabase.table("tenders").insert(insert_data).execute()
            if not res.data:
                raise Exception("Failed to insert tender metadata")

            tender_id = res.data[0]["id"]

            # 3. Build text for embedding
            desc = raw_tender.description or ""
            reqs = raw_tender.requirements or ""
            embed_text = (
                f"Tender: {raw_tender.title}\n"
                f"Procuring Entity: {raw_tender.procuring_entity}\n"
                f"Category: {raw_tender.category}\n"
                f"Province: {raw_tender.province}\n"
                f"Description: {desc}\n"
                f"Requirements: {reqs}"
            )

            # 4. Generate embedding (using gemini-embedding-001 768 dimensions)
            try:
                embedding = await generate_embedding(embed_text, supabase=supabase)
            except Exception as e:
                # Cleanup metadata if embedding fails
                supabase.table("tenders").delete().eq("id", tender_id).execute()
                raise Exception(f"Failed to generate embedding: {str(e)}") from e

            # 5. Insert embedding
            embed_res = (
                supabase.table("tender_embeddings")
                .insert({
                    "tender_id": tender_id,
                    "embedding": embedding,
                    "content_chunk": embed_text
                })
                .execute()
            )
            if not embed_res.data:
                raise Exception("Failed to insert tender embedding")

            ingested += 1

        except Exception as exc:
            logger.exception("Failed to ingest tender at index %d: %s", idx, str(exc))
            errors.append(
                TenderIngestErrorItem(
                    index=idx,
                    title=raw_tender.title,
                    reason=str(exc)
                )
            )

    return TenderIngestResponse(
        ingested=ingested,
        duplicates=duplicates,
        errors=errors
    )


# ── Sitemap + public preview (literal paths — before /{tender_id}) ────────────

_TENDER_PUBLIC_COLUMNS = (
    "id, title, procuring_entity, procuring_entity_verified, reference_number, "
    "category, sector, province, closing_date, description, scope_of_work, "
    "authenticity_status, source_url, is_active, requires_zaqa"
)


@router.get("/sitemap")
async def list_tenders_for_sitemap(supabase: Client = Depends(get_supabase)):
    """ID-only export of active tenders for sitemap generation."""
    rows = (
        supabase.table("tenders")
        .select("id, updated_at, created_at")
        .eq("is_active", True)
        .not_.in_("authenticity_status", ["suspicious", "fraudulent"])
        .order("closing_date", desc=False)
        .limit(50000)
        .execute()
    )
    return {
        "ids": [
            {
                "id": r["id"],
                "lastmod": r.get("updated_at") or r.get("created_at"),
            }
            for r in (rows.data or [])
        ]
    }


@router.get("/{tender_id}/public", response_model=TenderPublicPreview)
async def get_tender_public_preview(
    tender_id: str,
    supabase: Client = Depends(get_supabase),
) -> TenderPublicPreview:
    """Public tender preview for SEO and share previews. No auth required."""
    try:
        res = (
            supabase.table("tenders")
            .select(_TENDER_PUBLIC_COLUMNS)
            .eq("id", tender_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.exception("tender public preview query failed for id=%s", tender_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tender preview is temporarily unavailable.",
        ) from exc

    if not res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tender not found.",
        )

    row = res.data[0]
    if row.get("authenticity_status") in ("suspicious", "fraudulent"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tender not found.",
        )

    return TenderPublicPreview(**row)


# ── Detail (parametric — MUST be registered LAST among GET /tenders/*) ──────

@router.get("/{tender_id}", response_model=TenderResponse)
async def get_tender_detail(
    tender_id: str,
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase),
) -> TenderResponse:
    """Tender detail. Requires auth.

    Paid tier sees contact_*, document_urls, and full scope/criteria.
    Free tier sees those fields nulled out with `tier_gated=True` so the
    frontend can render an upgrade CTA in those slots.
    """
    try:
        res = (
            supabase.table("tenders")
            .select("*")
            .eq("id", tender_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.exception("tender detail query failed for id=%s", tender_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tender detail is temporarily unavailable.",
        ) from exc

    if not res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tender not found.",
        )

    row = res.data[0]

    # Migration 124: suspicious/fraudulent are admin-only, and the service_role
    # key bypasses the RLS that would otherwise hide them. Inactive rows are
    # likewise hidden from non-admins (consistent with list + public preview).
    is_admin = (current_user.get("role") or "") in ("admin", "superadmin")
    if not is_admin and (
        not row.get("is_active")
        or row.get("authenticity_status") in ("suspicious", "fraudulent")
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tender not found.",
        )

    tier_fields = _fetch_tier_fields(supabase, current_user["id"])
    paid = _is_paid_tier({**current_user, **tier_fields})

    if not paid:
        # Strip the paid-tier-only fields. Schema will accept None and
        # the tier_gated flag tells the frontend to show upgrade UI.
        row["contact_name"] = None
        row["contact_email"] = None
        row["contact_phone"] = None
        row["document_urls"] = None
        # Long-form fields are partially gated: keep scope_of_work because
        # it's marketing-useful, but redact eligibility/evaluation criteria
        # which are the core "do I qualify to bid" signal.
        row["eligibility_criteria"] = None
        row["evaluation_criteria"] = None

    row["tier_gated"] = not paid
    return TenderResponse(**row)
