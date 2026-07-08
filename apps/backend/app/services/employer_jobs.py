"""Employer-portal job listing create/list (draft until listing fee paid)."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, status
from supabase import Client

from app.api.v1.jobs import _fingerprint, _strip_html
from app.schemas.employer import EmployerJobCreateBody, EmployerJobRow
from app.services.embedding import generate_embedding
from app.services.embedding_inputs import build_job_embedding_text, job_task_type
from app.services.job_quality import apply_ingest_quality_to_job_data
from app.services.skill_resolver import resolve_skill_ids

logger = logging.getLogger(__name__)


def row_to_employer_job(row: dict[str, Any]) -> EmployerJobRow:
    return EmployerJobRow(
        id=str(row["id"]),
        title=row.get("title") or "",
        company=row.get("company"),
        location=row.get("location"),
        is_active=bool(row.get("is_active")),
        listing_paid_at=row.get("listing_paid_at"),
        created_at=row.get("created_at"),
        apply_url=row.get("apply_url"),
        apply_email=row.get("apply_email"),
        contact_phone=row.get("contact_phone"),
    )


async def create_employer_job(
    supabase: Client,
    *,
    employer_id: str,
    company_name: str,
    user_id: str,
    body: EmployerJobCreateBody,
) -> EmployerJobRow:
    description = _strip_html(body.description)
    title = body.title.strip()
    company = company_name.strip()

    fp = _fingerprint(title, company, description)
    existing = (
        supabase.table("job_fingerprints")
        .select("job_id")
        .eq("fingerprint", fp)
        .execute()
    )
    if existing.data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate job listing",
        )

    skill_ids: list[str] = []
    if body.skills_required:
        skill_ids = await resolve_skill_ids(
            body.skills_required,
            supabase=supabase,
            source="employer_job_create",
            user_id=user_id,
        )

    try:
        embedding = await generate_embedding(
            build_job_embedding_text(
                title=title,
                company=company,
                description=description,
                skills=body.skills_required,
                location=getattr(body, "location", None),
            ),
            task_type=job_task_type(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    job_data = body.model_dump(exclude_none=True, mode="json")
    job_data.pop("skills_required", None)
    original_phone = job_data.get("contact_phone")
    job_data["description"] = description
    job_data["title"] = title
    job_data["company"] = company
    job_data["employer_id"] = employer_id
    job_data["source"] = "partner"
    job_data["is_active"] = False
    job_data["admin_published"] = False
    job_data["updated_by_user_id"] = user_id
    job_data["embedding"] = embedding

    apply_ingest_quality_to_job_data(
        job_data,
        original_contact_phone=original_phone,
    )

    result = supabase.table("jobs").insert(job_data).execute()
    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to create job")
    job = result.data[0]

    supabase.table("job_fingerprints").insert(
        {"fingerprint": fp, "job_id": job["id"]}
    ).execute()
    for sid in skill_ids:
        supabase.table("job_skills").insert(
            {"job_id": job["id"], "skill_id": sid}
        ).execute()

    logger.info(
        "employer_job_created employer_id=%s job_id=%s skills=%d",
        employer_id,
        job["id"],
        len(skill_ids),
    )
    return row_to_employer_job(job)


def list_employer_jobs(supabase: Client, *, employer_id: str) -> list[EmployerJobRow]:
    result = (
        supabase.table("jobs")
        .select(
            "id, title, company, location, is_active, listing_paid_at, "
            "created_at, apply_url, apply_email, contact_phone"
        )
        .eq("employer_id", employer_id)
        .order("created_at", desc=True)
        .execute()
    )
    rows = result.data if isinstance(result.data, list) else []
    return [row_to_employer_job(r) for r in rows if isinstance(r, dict)]


def load_employer_job(
    supabase: Client,
    *,
    employer_id: str,
    job_id: str,
) -> dict[str, Any] | None:
    result = (
        supabase.table("jobs")
        .select("id, employer_id, listing_paid_at, is_active, title")
        .eq("id", job_id)
        .eq("employer_id", employer_id)
        .limit(1)
        .execute()
    )
    data = result.data
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def build_job_listing_reference(employer_id: str, job_id: str, timestamp: int) -> str:
    return f"zedapply-empjob-{employer_id}-{job_id}-{timestamp}"
