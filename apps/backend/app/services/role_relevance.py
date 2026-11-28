"""Target-role relevance: fuzzy title match against preferences.target_roles.

The old check was ``role.lower() in title.lower()`` on the *whole* role string,
so a role like "Economist – Cash Management Unit" never matched a title such as
"Senior Economist". We now compare significant tokens (plus acronyms such as
MEAL / M&E), and ignore the org-unit suffix after a dash or in brackets.
"""
from __future__ import annotations

import re
from typing import Iterable

_STOP = {
    "and", "of", "the", "for", "in", "at", "to", "a", "an", "unit", "department",
    "dept", "division", "section", "team", "office", "ministry", "senior", "junior",
    "lead", "head", "assistant", "associate", "intern", "trainee", "manager",
    "specialist", "consultant", "coordinator", "officer", "analyst", "expert",
    "accountability", "learning",
}
# Seniority/function words are weak: they only count when nothing stronger matched.
_WEAK = {"manager", "specialist", "consultant", "coordinator", "officer", "analyst", "assistant", "expert"}
_SYNONYMS = {
    "meal": {"monitoring", "evaluation", "m&e", "me"},
    "m&e": {"monitoring", "evaluation", "meal"},
    "economist": {"economics", "economist", "economic"},
    "planner": {"planning", "planner"},
}


def _tokens(text: str) -> list[str]:
    text = text.lower().replace("&", " & ")
    return [t for t in re.findall(r"[a-z][a-z&+#]{1,}", text) if t]


def _core_role(role: str) -> str:
    """Drop org-unit suffixes: 'Economist – Cash Management Unit' -> 'Economist'."""
    core = re.split(r"\s[-–—|,@]\s|\(", role, maxsplit=1)[0]
    acro = re.findall(r"\(([A-Za-z&]{2,10})\)", role)
    return " ".join([core, *acro]).strip() or role


def _expand(tokens: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for t in tokens:
        out.add(t)
        out.update(_SYNONYMS.get(t, ()))
    return out


def role_title_relevance(title: str | None, target_roles: Iterable[str] | None) -> tuple[float, str | None]:
    """Return (relevance 0..1, best matching role).

    1.0 = full role phrase in title; 0.5-0.9 = significant tokens overlap;
    0 = nothing relevant. Strong tokens (non-generic) are required for >0.5.
    """
    if not title or not target_roles:
        return 0.0, None
    title_l = title.lower()
    title_tokens = _expand(_tokens(title))
    best, best_role = 0.0, None
    for role in target_roles:
        if not isinstance(role, str) or not role.strip():
            continue
        core = _core_role(role)
        if core.lower() in title_l or role.lower() in title_l:
            return 1.0, role
        role_tokens = [t for t in _tokens(core) if t not in _STOP or t in _WEAK]
        strong = [t for t in role_tokens if t not in _WEAK]
        if not strong:
            continue
        strong_hit = [t for t in strong if _expand([t]) & title_tokens]
        if not strong_hit:
            continue
        frac = len(strong_hit) / len(strong)
        weak = [t for t in role_tokens if t in _WEAK]
        weak_hit = any(t in title_tokens for t in weak)
        score = 0.5 + 0.35 * frac + (0.1 if weak_hit else 0.0)
        if score > best:
            best, best_role = min(score, 0.95), role
    return best, best_role
