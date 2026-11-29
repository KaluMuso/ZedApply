"""Canonical matching weights (migration 192 / AGENTS.md). Mirror apps/frontend matching-weights-copy.ts."""
from __future__ import annotations

MATCH_WEIGHTS: dict[str, int] = {
    "semantic": 35,
    "skills": 40,
    "experience": 10,
    "location": 10,
    "recency": 5,
}

MATCH_WEIGHTS_HYBRID_LINE = (
    "Hybrid match: 35% semantic similarity + 40% skills overlap + "
    "10% experience + 10% location + 5% recency."
)

MATCH_SCORE_FAQ_ANSWER = (
    "Every job gets a 0–100 score from your CV. It's a blend of five signals: "
    "semantic similarity between your CV and the job description (35%), "
    "how your skills overlap with what the role asks for (40%), "
    "experience fit (10%), location (10%), and how fresh the listing is (5%). "
    "A job only counts as a match when you share at least 3 skills with it, or at least 2 skills that make up 30% or more of the skills it lists. Each match shows you the full breakdown."
)
