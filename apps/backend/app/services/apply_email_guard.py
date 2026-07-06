"""Post-extraction accuracy guard for LLM-extracted apply emails.

LLMs occasionally "helpfully" construct an application email that was never
in the advert (e.g. hr@company.com guessed from the company name). A wrong
apply_email is worse than none — applicants mail a stranger and never hear
back — so every scraped/ingested apply_email must literally appear in the
raw source text it was extracted from, or it is dropped.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def validate_extracted_apply_email(
    apply_email: str | None,
    source_text: str | None,
    *,
    context: str = "extraction",
) -> str | None:
    """Return apply_email only if it appears (case-insensitively) in source_text.

    - Empty/None email -> None.
    - Empty source text -> email kept unchanged (nothing to validate against;
      dropping legitimate emails would be a regression on paths that don't
      retain the raw text).
    - Email absent from the source -> None, with a warning log.
    """
    email = (apply_email or "").strip()
    if not email:
        return None
    source = source_text or ""
    if not source.strip():
        return email
    if email.lower() in source.lower():
        return email
    logger.warning(
        "%s: dropping apply_email %r — not present in the scraped source text",
        context,
        email,
    )
    return None
