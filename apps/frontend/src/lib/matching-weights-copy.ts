/**
 * Canonical matching weights (migration 192 / AGENTS.md invariants).
 * Keep marketing, FAQ, and Bwana-facing site copy aligned with prod RPC.
 */
export const MATCH_WEIGHTS = {
  semantic: 35,
  skills: 40,
  experience: 10,
  location: 10,
  recency: 5,
} as const;

export const MATCH_WEIGHT_COMPONENT_COUNT = 5;

/** One-line summary for step cards and hero subcopy. */
export const MATCH_WEIGHTS_HYBRID_LINE =
  "Hybrid match: 35% semantic similarity + 40% skills overlap + 10% experience + 10% location + 5% recency.";

/** Homepage / pricing FAQ answer for “What's the matching score?” */
export const MATCH_SCORE_FAQ_ANSWER =
  "Every job gets a 0–100 score from your CV. It's a blend of five signals: semantic similarity between your CV and the job description (35%), how your skills overlap with what the role asks for (40%), experience fit (10%), location (10%), and how fresh the listing is (5%). A job only counts as a match when you share at least 3 skills with it, or at least 2 skills that make up 30% or more of the skills it lists. Each match shows you the full breakdown.";

/** Labels + weight % for score breakdown visuals (bar width = weight, not sub-score). */
export const MATCH_WEIGHT_BARS = [
  { label: "Semantic similarity", pct: MATCH_WEIGHTS.semantic, bar: "bg-emerald-500" },
  { label: "Skills overlap", pct: MATCH_WEIGHTS.skills, bar: "bg-amber-500" },
  { label: "Experience fit", pct: MATCH_WEIGHTS.experience, bar: "bg-sky-500" },
  { label: "Location", pct: MATCH_WEIGHTS.location, bar: "bg-violet-500" },
  { label: "Recency", pct: MATCH_WEIGHTS.recency, bar: "bg-slate-400" },
] as const;

/** Bullet list for transparent scoring section. */
export const MATCH_WEIGHT_BULLETS = [
  {
    title: "Semantic similarity (35%)",
    body: "Vector match between your CV and the job description",
  },
  {
    title: "Skills overlap (40%)",
    body: "How many of the skills the job asks for you have. A job needs at least 3 shared skills, or at least 2 that cover 30% of its listed skills, to count as a match",
  },
  {
    title: "Experience fit (10%)",
    body: "Seniority and years aligned with what the role asks for",
  },
  {
    title: "Location (10%)",
    body: "Province, remote/hybrid preference, and commute signals",
  },
  {
    title: "Recency (5%)",
    body: "Fresh listings score slightly higher so you see active roles first",
  },
] as const;
