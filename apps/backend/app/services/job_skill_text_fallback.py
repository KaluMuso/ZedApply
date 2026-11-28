"""Deterministic job-skill extraction from title/requirements/description text.

Why: ``job_skills`` is only filled from (a) scraper-supplied ``skills_required``
(usually empty) and (b) LLM enrichment, which silently returns an empty result
on OpenRouter 429 / open circuit. Those jobs then score 0 on the skills
component. This module scans the job text for known canonical skill names and
aliases (``skills`` + ``skill_aliases`` tables) with no LLM call, so ingest and
the backfill script always produce *some* skill links.

The normalisation mirrors migration 188's SQL text-overlap fallback:
``lower(text)`` with every run of chars outside ``[a-z0-9+#]`` replaced by a space.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Iterable, Optional

logger = logging.getLogger(__name__)

# Generic / soft terms: match nearly every listing and carry no signal.
# Mirrored in migration 188 (public.match_jobs_for_user v9).
GENERIC_SKILL_TERMS = frozenset({
    "communication", "communication skills", "teamwork", "team player", "leadership",
    "management", "microsoft office", "ms office", "microsoft word", "ms word",
    "computer literacy", "problem solving", "time management", "interpersonal skills",
    "organisational skills", "organizational skills", "attention to detail",
    "english", "driving", "customer service", "hard working", "flexibility",
})

_NORM_RE = re.compile(r"[^a-z0-9+#]+")
MAX_NGRAM = 4
MAX_TEXT_CHARS = 6000
DEFAULT_MAX_SKILLS = 15


def normalize_text(text: Optional[str]) -> str:
    return _NORM_RE.sub(" ", (text or "").lower()).strip()


def usable_term(term: str) -> bool:
    n = normalize_text(term)
    return len(n) >= 3 and n not in GENERIC_SKILL_TERMS


def build_vocabulary(skill_rows: Iterable[dict], alias_rows: Iterable[dict]) -> dict[str, str]:
    """Map normalised term -> skill_id (canonical rows win over aliases)."""
    vocab: dict[str, str] = {}
    for row in alias_rows:
        if row.get("alias") and row.get("skill_id") and usable_term(row["alias"]):
            vocab[normalize_text(row["alias"])] = str(row["skill_id"])
    for row in skill_rows:
        if row.get("name") and row.get("id") and usable_term(row["name"]):
            vocab[normalize_text(row["name"])] = str(row["id"])
    return vocab


def extract_skill_ids(
    vocab: dict[str, str],
    *,
    title: Optional[str],
    description: Optional[str] = None,
    requirements: Optional[Iterable[str]] = None,
    max_skills: int = DEFAULT_MAX_SKILLS,
) -> list[str]:
    """Skill ids whose name/alias appears as a whole phrase in the job text."""
    parts = [title or "", *(requirements or []), (description or "")[:MAX_TEXT_CHARS]]
    tokens = normalize_text(" . ".join(parts)).split()
    found: list[str] = []
    seen: set[str] = set()
    for i in range(len(tokens)):
        for n in range(MAX_NGRAM, 0, -1):
            if i + n > len(tokens):
                continue
            sid = vocab.get(" ".join(tokens[i:i + n]))
            if sid and sid not in seen:
                seen.add(sid)
                found.append(sid)
                break
        if len(found) >= max_skills:
            break
    return found


def load_vocabulary(supabase: Any) -> dict[str, str]:
    """Load skills + aliases from the DB (paged; sync supabase-py)."""
    def _page(table: str, cols: str) -> list[dict]:
        out: list[dict] = []
        start = 0
        while True:
            res = supabase.table(table).select(cols).range(start, start + 999).execute()
            data = res.data or []
            out.extend(data)
            if len(data) < 1000:
                return out
            start += 1000

    return build_vocabulary(_page("skills", "id, name"), _page("skill_aliases", "alias, skill_id"))


_VOCAB_TTL_SECONDS = 3600
_vocab_cache: tuple[float, dict[str, str]] | None = None


def get_vocabulary(supabase: Any) -> dict[str, str]:
    """Process-wide cached vocabulary (1h) so per-job ingest stays cheap."""
    global _vocab_cache
    now = time.monotonic()
    if _vocab_cache and now - _vocab_cache[0] < _VOCAB_TTL_SECONDS:
        return _vocab_cache[1]
    vocab = load_vocabulary(supabase)
    _vocab_cache = (now, vocab)
    return vocab


def attach_text_fallback_skills(
    supabase: Any,
    job_id: str,
    *,
    title: Optional[str],
    description: Optional[str],
    requirements: Optional[Iterable[str]] = None,
    vocab: Optional[dict[str, str]] = None,
) -> int:
    """Link text-derived skills to a job that has none. Returns links inserted."""
    try:
        existing = (
            supabase.table("job_skills").select("skill_id").eq("job_id", job_id).limit(1).execute()
        )
        if existing.data:
            return 0
        vocab = vocab if vocab is not None else get_vocabulary(supabase)
        ids = extract_skill_ids(
            vocab, title=title, description=description, requirements=requirements
        )
        for sid in ids:
            supabase.table("job_skills").insert({"job_id": job_id, "skill_id": sid}).execute()
        return len(ids)
    except Exception as exc:  # never block ingest
        logger.warning("text fallback skills failed job=%s: %s", job_id, exc)
        return 0
