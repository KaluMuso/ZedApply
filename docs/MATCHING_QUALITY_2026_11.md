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
  Non-job titles excluded (`is_non_job_title`). Weights unchanged (50/25/10/10/5).
- `services/job_skill_text_fallback.py`: deterministic extraction used at ingest when
  enrichment yields nothing, and by `scripts/backfill_job_skills_text.py`.
- `services/role_relevance.py`: token/acronym-aware target-role match, bonus = 6 x relevance,
  preference cap 6 -> 9.
- `services/non_job_listing.py`: same filter applied at read time so already-stored matches vanish.
- `/matches` payload now carries `skills`/`skills_required`.
- Frontend scores rounded to whole percentages.

## Production runbook
1. Apply migration `188_match_skills_text_fallback_non_job_exclusion.sql`.
2. Backfill job skills (no LLM): `cd apps/backend && python scripts/backfill_job_skills_text.py` (dry run), then `--apply`.
3. Refresh IDF: `REFRESH MATERIALIZED VIEW public.skill_idf;` (see migration 181 cron).
4. Re-score stored matches (preserves status/quota): `python scripts/rescore_matches.py --all` (dry run), then `--apply`;
   or one user: `--user-id <uuid> --apply`.
5. New matches arrive via the normal nightly `POST /api/v1/admin/batch-match`.
