# Matching quality fix, 2026-11-28

## Symptom
Matches for an economist (40+ skills, target roles Economist / MEAL Officer / Planner)
were driven by semantic similarity only; a training programme was matched as a job;
the dashboard showed "Best match 69.7206%".

## Root causes
1. `job_skills` is filled only from scraper `skills_required` (normally empty) and
   LLM enrichment (`job_enricher.enrich_job`), which returns an empty result on
   OpenRouter 429 / open circuit (`job_enricher.py`, swallowed `RateLimitError`).
   RPC (migration 182) therefore scored 0/25 on skill-less jobs, and 25/25 on a job
   whose only skill was a generic one the user had (`/ SUM(idf)` with a tiny denominator).
2. `apply_preferences_to_match` compared the whole role string as a substring of the
   title (`"economist - cash management unit" in title`), which never matches.
3. No non-job filter anywhere in matching.
4. `/matches` hydrated `jobs(*)` without `job_skills`, so the payload always showed
   `skills = []` even when links existed.
5. Frontend rendered raw floats.

## Fixes
- Migration `188`: skills = GREATEST(job_skills ratio, text ratio). Text ratio counts
  distinct user skills (name or alias, generic terms excluded) found as whole phrases in
  title + requirements + description, saturating at 5 (x0.6 when job has >= 3 job_skills).
  Sparse job_skills ratio uses denominator >= 3; generic skills never count in numerator.
  Non-job titles excluded (`is_non_job_title`). Weights 50/25/10/10/5 at the time (superseded by 192).
- `services/job_skill_text_fallback.py`: deterministic extraction used at ingest when
  enrichment yields nothing, and by `scripts/backfill_job_skills_text.py`.
- `services/role_relevance.py`: token/acronym-aware target-role match, bonus = 6 x relevance,
  preference cap 6 -> 9.
- `services/non_job_listing.py`: same filter applied at read time so already-stored matches vanish.
- `/matches` payload now carries `skills`/`skills_required`.
- Frontend scores rounded to whole percentages.

## Owner rules, migration 192
- Skill gate: a job only matches when the user shares >= 3 skills OR (>= 2 shared skills AND >= 30% of the job's listed skills). One shared skill never passes (migration 194).
  Shared = distinct union of job_skills matches and text-derived matches; generic skills never count.
  Listed = the job's non-generic required job_skills; with none, only the 3+ branch applies.
  Internships/apprenticeships follow the same gate. Stored matches that fail it are hidden at read
  time (`services/skill_gate.py`) unless saved/applied; the counts are computed from
  `matched_skills` and the embedded `job_skills` (no new columns).
- Weights: semantic 35 / skills 40 / experience 10 / location 10 / recency 5 (sem gate 10 -> 7, same similarity).
- Explainability: `skills_matched_count` and `job_skills_total` (null when unknown) on RPC rows and
  `MatchResult`; match card text "You have 5 of the 15 skills this job asks for".
- Rollback: re-run the 188 body (see ROLLBACK_NOTES.md).
- Runbook: apply `192_skill_gate_weights.sql` (and its migration registry row), deploy the backend, then
  `python scripts/rescore_matches.py --all --apply` (rows that fail the gate drop to score 0; saved/applied are kept).

## Production runbook
1. Apply migration `188_match_skills_text_fallback_non_job_exclusion.sql`.
2. Backfill job skills (no LLM): `cd apps/backend && python scripts/backfill_job_skills_text.py` (dry run), then `--apply`.
3. Refresh IDF: `REFRESH MATERIALIZED VIEW public.skill_idf;` (see migration 181 cron).
4. Re-score stored matches (preserves status/quota): `python scripts/rescore_matches.py --all` (dry run), then `--apply`;
   or one user: `--user-id <uuid> --apply`.
5. New matches arrive via the normal nightly `POST /api/v1/admin/batch-match`.
