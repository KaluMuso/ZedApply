"""Greeting-name sanitising for outbound messages."""
from __future__ import annotations

import re

_PLACEHOLDERS = frozenset({
    "n/a", "na", "n.a", "none", "null", "nil", "unknown", "undefined", "test",
    "tester", "user", "name", "firstname", "lastname", "fullname", "admin",
    "progress", "profile", "summary", "cv", "resume", "curriculum", "vitae",
    "applicant", "candidate", "student", "mr", "mrs", "ms", "dr", "sir",
    "madam", "xxx", "asdf", "abc",
})
_LETTERS = re.compile(r"^[A-Za-z][A-Za-z'’\-]{1,29}$")


def usable_first_name(full_name: str | None) -> str | None:
    """First name safe to greet with, or None for placeholder/garbage values.

    Rejects values like "N/A", "PROGRESS" (a CV heading parsed as a name),
    digits/symbols, single letters and shouted single ALL-CAPS tokens. Callers
    fall back to a neutral greeting ("there").
    """
    text = (full_name or "").strip()
    if not text:
        return None
    first = text.split()[0].strip(".,;:()[]")
    if first.lower() in _PLACEHOLDERS or text.lower() in _PLACEHOLDERS:
        return None
    if not _LETTERS.match(first):
        return None
    if len(first) > 2 and first.isupper():
        return None
    return first
