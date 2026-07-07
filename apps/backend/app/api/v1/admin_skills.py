"""Admin skill dictionary — pending raw skills, merges, and review queue."""
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import get_supabase, require_admin
from app.schemas.skills_dictionary import (
    CanonicalSkill,
    MergeRawSkillRequest,
    MergeRawSkillResponse,
    PendingRawSkillRow,
    PendingRawSkillsResponse,
    RawSkillMapping,
    SkillDismissResponse,
    SkillMergeRequest,
    SkillMergeResponse,
    SkillReviewQueueResponse,
    SkillReviewSuggestion,
)
from app.services import skill_review, skills_dictionary

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/skills",
    tags=["Admin"],
    dependencies=[Depends(require_admin)],
)


@router.get("/pending", response_model=PendingRawSkillsResponse)
async def list_pending_raw_skills(supabase=Depends(get_supabase)):
    """Raw scraper skills awaiting canonical mapping (by occurrences desc)."""
    rows = skills_dictionary.list_pending_raw_skills(supabase)
    return PendingRawSkillsResponse(
        pending=[PendingRawSkillRow(**row) for row in rows]
    )


@router.post("/merge", response_model=MergeRawSkillResponse)
async def merge_raw_skill(
    body: MergeRawSkillRequest,
    supabase=Depends(get_supabase),
):
    """Map a raw skill row to a canonical name (create canonical if missing)."""
    try:
        canon_row, mapping_row = skills_dictionary.merge_raw_to_canonical(
            supabase,
            body.raw_skill_id,
            body.canonical_skill_name,
        )
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Raw skill mapping not found",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except RuntimeError:
        logger.exception("merge_raw_skill failed for %s", body.raw_skill_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to merge skill mapping",
        )

    return MergeRawSkillResponse(
        raw_skill_id=body.raw_skill_id,
        canonical_skill=CanonicalSkill(**canon_row),
        mapping=RawSkillMapping(**mapping_row),
    )


# ── Canonicalization review queue (duplicate `skills` rows) ─────────


@router.get("/review-queue", response_model=SkillReviewQueueResponse)
async def skill_review_queue(
    limit: int = Query(default=skill_review.REVIEW_QUEUE_LIMIT, ge=1, le=100),
    supabase=Depends(get_supabase),
):
    """Suggested duplicate merges: raw/auto skills with a close canonical.

    Similarity comes from pg_trgm (skill_review_queue RPC, migration 180)
    with a Python-side embedding-cosine fallback when the RPC is missing.
    Occurrences = job_skills + user_skills rows referencing the candidate.
    """
    rows = skill_review.list_review_suggestions(supabase, limit=limit)
    return SkillReviewQueueResponse(
        suggestions=[SkillReviewSuggestion(**row) for row in rows]
    )


@router.post("/{candidate_id}/merge", response_model=SkillMergeResponse)
async def merge_skill_candidate(
    candidate_id: UUID,
    body: SkillMergeRequest,
    supabase=Depends(get_supabase),
):
    """Merge a duplicate skill into a canonical one.

    Repoints job_skills + user_skills (deleting rows that would collide
    with an existing target reference), records the candidate name as a
    skill_alias, and stamps skills.canonical_of + merged_at.
    """
    try:
        result = skill_review.merge_candidate(
            supabase, str(candidate_id), str(body.into_id)
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    except Exception:
        logger.exception("skill merge failed candidate=%s", candidate_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to merge skill",
        )
    return SkillMergeResponse(**result)


@router.post("/{candidate_id}/dismiss", response_model=SkillDismissResponse)
async def dismiss_skill_candidate(
    candidate_id: UUID,
    supabase=Depends(get_supabase),
):
    """Keep the candidate as its own canonical (drop it from the queue)."""
    try:
        result = skill_review.dismiss_candidate(supabase, str(candidate_id))
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        )
    except Exception:
        logger.exception("skill dismiss failed candidate=%s", candidate_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to dismiss skill",
        )
    return SkillDismissResponse(**result)
