"""Canonical embedding-input construction for jobs and CVs.

Every job/CV was embedded from a hand-built string scattered across ~10 call
sites — most used ``"<title> <company> <description>"`` but the deep-enrich path
capped the description at 4000 chars, so the *same job* embedded differently
depending on which ingest path touched it last. This module is the single
source of truth.

The *structured* form (job skills + location in the text, and an asymmetric
``taskType``: RETRIEVAL_DOCUMENT for jobs, RETRIEVAL_QUERY for CVs) is gated
behind ``settings.structured_embedding_input``. OFF reproduces the legacy text
and leaves ``taskType`` unset, so routing the call sites through here is a
no-op until a coordinated corpus re-embed flips the flag.
"""
from __future__ import annotations

from collections.abc import Sequence

from app.core.config import get_settings

# gemini-embedding-001 taskTypes for asymmetric retrieval: a CV is the "query"
# searching the corpus of job "documents".
JOB_TASK_TYPE = "RETRIEVAL_DOCUMENT"
CV_TASK_TYPE = "RETRIEVAL_QUERY"


def _structured_enabled(override: bool | None) -> bool:
    if override is not None:
        return override
    return get_settings().structured_embedding_input


def build_job_embedding_text(
    *,
    title: str,
    company: str | None = None,
    description: str | None = None,
    skills: Sequence[str] | None = None,
    location: str | None = None,
    structured: bool | None = None,
) -> str:
    """Text to embed for a job.

    Legacy mode returns ``"<title> <company> <description>"`` byte-for-byte (the
    global 32k truncation in ``generate_embedding`` still applies). Structured
    mode adds required skills + location — the discriminating signal that the
    job embedding omitted entirely — as labelled lines.
    """
    if not _structured_enabled(structured):
        return f"{title} {company or ''} {description or ''}"

    lines = [f"Job title: {(title or '').strip()}"]
    if company and company.strip():
        lines.append(f"Company: {company.strip()}")
    if location and location.strip():
        lines.append(f"Location: {location.strip()}")
    skill_list = [s.strip() for s in (skills or []) if s and s.strip()]
    if skill_list:
        lines.append(f"Required skills: {', '.join(skill_list)}")
    if description and description.strip():
        lines.append(f"Description: {description.strip()}")
    return "\n".join(lines)


def build_cv_embedding_text(raw_text: str | None, *, structured: bool | None = None) -> str:
    """Text to embed for a user's CV.

    Both modes use the extracted document text — structuring the CV needs parsed
    fields that aren't available at every call site, so the CV-side lever in this
    foundation is the ``taskType`` asymmetry (see ``cv_task_type``), not the text.
    Kept as a function so a future structured CV summary is a one-place change.
    """
    return raw_text or ""


def job_task_type(structured: bool | None = None) -> str | None:
    """RETRIEVAL_DOCUMENT when structured embeddings are on, else None (untyped)."""
    return JOB_TASK_TYPE if _structured_enabled(structured) else None


def cv_task_type(structured: bool | None = None) -> str | None:
    """RETRIEVAL_QUERY when structured embeddings are on, else None (untyped)."""
    return CV_TASK_TYPE if _structured_enabled(structured) else None
