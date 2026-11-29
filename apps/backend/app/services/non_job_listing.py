"""Detect non-job listings (training programmes, courses, webinars, scholarships).

Scrapers occasionally ingest "Consulting 101: Free 3-Month Skills Programme"
style postings. They are not vacancies and must not be matched to users.
The same pattern is mirrored in SQL (migrations 188/198, ``public.is_non_job_title``)
so the RPC and the API feed agree. Internships / apprenticeships that carry an
explicit employment_type are kept unless the title is clearly a free course /
programme (migration 198): "Consulting 101: Free 3-Month Skills Programme" is
hidden even when labelled internship, while "Graduate Trainee - Finance" stays.
"""
from __future__ import annotations

import re
from typing import Any, Optional

# Keep in sync with public.is_non_job_title() in migration 198.
NON_JOB_TITLE_PATTERN = (
    r"(^|[^a-z])("
    r"free\s+(\d+[\s-]*(month|week|day)s?\s+)?(online\s+)?"
    r"(skills?\s+)?(programme|program|course|training|workshop|webinar|bootcamp)"
    r"|(skills?|training|learning|online|short|certificate|certification)\s+"
    r"(programme|program|course)s?"
    r"|webinar|masterclass|bootcamp|workshop"
    r"|scholarship|bursary|fellowship\s+programme"
    r"|enrol(l)?ment\s+open|course\s+registration|open\s+day"
    r")([^a-z]|$)"
)
_NON_JOB_RE = re.compile(NON_JOB_TITLE_PATTERN, re.IGNORECASE)

# Strong course signals: apply to EVERY employment_type (migration 198).
STRONG_NON_JOB_TITLE_PATTERN = (
    r"(^|[^a-z0-9])("
    r"free\s+(\d+[\s-]*(month|week|day)s?\s+)?(online\s+)?"
    r"(skills?\s+)?(programme|program|course|training|workshop|webinar|bootcamp)"
    r"|(skills?|short|online|certificate|certification)\s+(programme|program|course)s?"
    r"|\d+[\s-]*(month|week|day)s?\s+(skills?|training)\s+(programme|program|course)"
    r"|101"
    r"|webinar|masterclass|bootcamp|workshop"
    r"|scholarship|bursary"
    r"|enrol(l)?ment\s+open|course\s+registration|open\s+day"
    r")([^a-z0-9]|$)"
)
_STRONG_RE = re.compile(STRONG_NON_JOB_TITLE_PATTERN, re.IGNORECASE)

# Job types a user may explicitly opt into; only the strong pattern applies.
_OPTED_IN_TYPES = {"internship", "apprenticeship", "industrial_attachment"}


def is_non_job_listing(
    title: Optional[str], employment_type: Optional[str] = None
) -> bool:
    """True when the title looks like a course/training/webinar/scholarship."""
    if not title:
        return False
    if _STRONG_RE.search(title):
        return True
    if (employment_type or "").strip().lower() in _OPTED_IN_TYPES:
        return False
    return bool(_NON_JOB_RE.search(title))


def job_row_is_non_job(job: Optional[dict[str, Any]]) -> bool:
    if not isinstance(job, dict):
        return False
    return is_non_job_listing(job.get("title"), job.get("employment_type"))
