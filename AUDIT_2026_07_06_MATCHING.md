# Matching Pipeline Audit — 2026-07-06

Scope: "matches are not working the way they should" — semantic relevance and
scoring quality. Read-mostly audit with targeted fixes (migration 177 + two
backend patches). No DB access; all schema claims verified against migration
SQL in `infra/supabase/migrations/`.

## 1. Pipeline map

| Stage | Where | Notes |
|---|---|---|
| CV embedding | `apps/backend/app/services/cv_ingest.py:163`, `apps/backend/app/api/v1/cv.py:516` | `generate_embedding(raw_text)` — whole raw CV text (truncated 32k chars), cached in `ai_cache` by sha256 |
| Job embedding | `apps/backend/app/api/v1/jobs.py:1177` (ingest), `services/deep_enrich.py:505,767`, `services/employer_jobs.py:69`, admin paths | `title + company + description` |
| Embedding backend | `apps/backend/app/services/embedding.py` | gemini-embedding-001, 768-dim Matryoshka (`outputDimensionality`), OpenRouter fallback, dimension enforced by `_ensure_embedding_dim` |
| Skills canonicalization | `apps/backend/app/services/skill_resolver.py` | alias dict → exact → trigram → pgvector → auto-insert; used by BOTH `user_skills` (CV upload) and `job_skills` (ingest/enrich). `job_skills.is_required` defaults `true` (001:104) |
| Scoring RPC | `match_jobs_for_user` — **live definition: migration 166** (now superseded by **177**, this audit) | semantic ramp `((sim−0.55)/0.20)*50` + 20 skills + 15 experience + 10 location + 5 recency; hard floor 35; excludes inactive / review-required / expired / no-embedding / hidden-employer jobs |
| Experience helper | `compute_experience_score` (060 → 177) | multiplier [0.5, 1.0]; NULL/NULL case was 1.0 (fixed → 0.75) |
| Nightly batch | `apps/backend/app/services/batch_matching.py` | per active user: RPC (limit capped to remaining monthly quota) → `store_matches` upsert → `credit_matches_for_cycle` RPC (146, atomic) → prune uncredited batch rows >7 days |
| Quota/credits | `services/matching.py` (`check_match_quota`, `credit_matches_for_cycle`), `services/match_quota.py`, migration 146 | Lusaka calendar month, credited-unique-jobs counting; atomic, TOCTOU-safe |
| Feed | `GET /matches` → `fetch_delivered_match_rows` (`services/matching.py:148`) | credited + status active + `score >= 50` + `include_in_default_feed` visibility; preference re-rank cap +6; placement boost cap +8 |
| Refresh | `POST /matches/refresh` (`api/v1/matches.py:770`) | cached batch, falls through to on-demand RPC when batch empty |
| Auto-match cron | `POST /matches/cron-tick`, `/matches/send-notifications` | per-tier cadence; digests via `_send_due_digest` |

Weights documented as 50/20/15/10/5 (migration 060) are still structurally
present, but see F4 — the *effective* semantic weight is ~35/100 in the
measured embedding space.

## 2. Findings

| # | Sev | Where | Symptom | Status |
|---|-----|-------|---------|--------|
| F1 | P0 | `apps/backend/app/services/job_activation.py` | The tender-leak fix described as "tender_notice title gate in job_activation.py" is **not present in this checkout** (no tender gate anywhere in the job ingest path; verified via repo-wide grep). If it lives only in another agent's unmerged branch, tender notices will keep entering `jobs` and matching. | **Verify it lands** (instructed not to re-implement) |
| F2 | P1 | `compute_experience_score`, migration 060:32 (kept by 166) | Jobs with NO experience data scored a *perfect* 15/15, while a real job stating requirements the user misses scores as low as 7.5. No-signal beat real-signal — exactly the profile of the 57-scored "Consultancy Expert Database Registration". | **Fixed** — migration 177: both-NULL → neutral 0.75 (11.25/15) |
| F3 | P1 | `match_jobs_for_user` location term, migration 166:122-131 | Location = exact string equality only: user "Lusaka" vs job "Lusaka, Zambia" → 0/10, while any remote/hybrid job always got 10/10. Local relevant jobs systematically lost 10 points to remote junk. | **Fixed** — migration 177: case-insensitive bidirectional containment |
| F4 | P1 | Scoring design (migration 166 header documents measurements) | Band compression: in this embedding space unrelated pairs ≈ 0.55 sim, best genuine ≈ 0.69 → semantic really spans 0–35 of its 50. Meanwhile up to 30 points (exp 15 + loc 10 + rec 5) are earnable with zero relevance, so a fresh remote no-experience-info job needed only sim ≈ 0.63 to clear the 50 display threshold. 177 trims the junk floor to ≈ 26.25 but the structural imbalance remains. | Documented — retune with data (see §3) |
| F5 | P1 | `min_score=50` (`api/v1/matches.py:88`, RPC default) | Display threshold sits inside the noise band given F4. Cannot measure the 50–60 "junk zone" share from the repo (no DB access). | Documented — measurement SQL in §3 |
| F6 | P2 | `api/v1/matches.py:296` (`_send_due_digest`), `:879` (`_run_matching_task`) | Digest queries didn't filter `status` — **dismissed matches could be re-sent** in WhatsApp/email digests. | **Fixed** — both queries now filter to `_MATCH_ACTIVE_STATUSES`; test `tests/test_digest_excludes_dismissed.py` |
| F7 | P2 | `services/placement_matching.py:127,133` | `run_placement_matching_for_user` read `match["score"]`, but RPC-normalized rows carry `final_score` → every score read as 0; sort/truncation arbitrary, student bonus applied to 0. (Function currently has no callers — latent.) | **Fixed** — shared `match_row_score()` helper; boost writes both keys; tests added |
| F8 | P2 | `jobs.posted_at DEFAULT NOW()` (001:94) + recency term | Recency rewards *scrape* time, not posting time: re-scraped stale listings get the full 5 points. Bounded impact (5 pts). | Documented |
| F9 | P2 | RPC skills term (name-based `s.name = ANY(v_user_skills)`) | Overlap compares canonical *names*, not `skill_id`; robust only while both sides pass through `skill_resolver`. Also every skill weighs equally — generic skills ("communication", "computer literacy", "microsoft excel") inflate overlap on irrelevant listings. | Documented |
| F10 | P2 | `embedding.py` + embed-text choice | No Gemini `taskType` set; CV embedded as raw full text vs job as title+company+description. This asymmetry is a likely contributor to the narrow 0.55–0.69 similarity band (F4). Changing it invalidates all stored embeddings — needs a planned re-embed. | Documented |
| F11 | info | — | Audit checks that PASSED: (a) both sides use real embeddings, 768-dim enforced end-to-end (007 aligned columns; `_ensure_embedding_dim`); (b) components normalized 0–1 before weighting, formula matches 060 weights; (c) jobs with 0 required skills score 0/20 (COALESCE → 0), not free points; (f) exclusions correct (`is_active`, `is_review_required`, `closing_date`, `embedding IS NOT NULL`, hidden employer); quota crediting atomic (146). | — |

## 3. Prioritized recommendations

1. **Confirm the tender gate actually shipped (F1).** `grep -ri tender
   apps/backend/app/services/job_activation.py` returns nothing on this
   branch. Until it lands, tender notices keep polluting matches. Also
   consider a one-off cleanup: deactivate existing `jobs` rows whose title
   matches tender patterns and delete their `matches` rows.
2. **Apply migration 177** (this audit): neutral experience prior +
   containment location match. Expected effect: vague listings drop ~3.75
   pts; genuinely local jobs gain up to 10 pts; relevant jobs move up.
3. **Measure before retuning the 50/20/15/10/5 weights.** Run against prod:
   ```sql
   -- score histogram of stored matches (junk zone = 50-60)
   SELECT width_bucket(score, 0, 100, 20) AS bucket,
          MIN(score)::int AS lo, MAX(score)::int AS hi, COUNT(*)
   FROM matches GROUP BY 1 ORDER BY 1;
   -- component contribution profile of the 50-60 band vs 70+
   SELECT CASE WHEN score < 60 THEN '50-60' ELSE '70+' END AS band,
          AVG(vector_score) sem, AVG(skill_score) sk,
          AVG(experience_score) exp, AVG(location_score) loc,
          AVG(recency_score) rec
   FROM matches WHERE score >= 50 AND (score < 60 OR score >= 70) GROUP BY 1;
   ```
   If the 50–60 band is dominated by exp+loc+rec (it will be, per F4), either
   raise `min_score` to ~55 **or** rescale semantic to the measured band and
   shrink the non-semantic free pool. A cheap structural option: make the
   floor semantic-gated (`sem_score >= 10` AND total ≥ 50) so nothing with
   near-zero relevance can surface on ancillary points alone.
4. **Collect relevance labels to drive the retune.** `match_dismissed`
   analytics events already carry a `reason` (migration 097); add
   dismiss-reason="not relevant" rate per score band + apply-through rate
   (`status='applied'`) per band. Two weeks of that data is enough to pick
   the threshold and re-fit weights by logistic regression over the five
   components (they're all persisted per match row — the training set
   already exists).
5. **Fix the semantic band itself (F10, bigger win than weight shuffling):**
   embed with `taskType: SEMANTIC_SIMILARITY` (or QUERY/DOCUMENT pairing),
   and embed a structured CV summary (title/skills/experience) rather than
   raw CV text. Requires re-embedding all CVs + jobs (cached, ~one-off cost)
   and a recalibrated ramp — do it behind an A/B on the labels from (4).
6. **Skills term hardening (F9):** compare by `skill_id`, and consider
   IDF-style down-weighting of ubiquitous skills so "communication" doesn't
   count as much as "quickbooks".
7. **Recency honesty (F8):** when the scraper knows the source posted date,
   pass it through; otherwise consider capping recency for `source='scraper'`
   rows re-ingested via the dedupe/merge path.

## 4. What changed in this audit

- `infra/supabase/migrations/177_match_scoring_null_experience_and_location.sql`
  — new (F2 + F3). Preserves 166 verbatim otherwise; re-pins `search_path`;
  rollback recorded in `ROLLBACK_NOTES.md`.
- `apps/backend/app/api/v1/matches.py` — digest queries exclude dismissed
  matches (F6).
- `apps/backend/app/services/placement_matching.py` — `match_row_score()`
  helper fixes the score/final_score key mismatch (F7).
- Tests: `tests/test_migration_177_match_scoring_fixes.py` (new),
  `tests/test_digest_excludes_dismissed.py` (new),
  `tests/test_placement_matching.py` (extended),
  `tests/test_migration_138_match_jobs_power_hidden_employer.py`
  (latest-definition guard bumped 166 → 177).
- Full backend suite: **1627 passed**.

## 4. Retune executed (2026-07-07, migration 178)

Measurement run against prod confirmed §3 exactly: 165/199 stored matches
(83%) sat in the 50-60 band with component averages sem 30.1 / skills 2.8 /
exp 14.8 / loc 2.7 / rec 4.0, versus the 70+ band at sem 34 / skills 18 /
exp 15 / rec 4.4. Skills overlap is the only strong discriminator;
experience and recency are near-constants. Zero dismiss/apply labels exist
(199 matches, 12 users), so the logistic refit of §3(4) is not yet possible.

Applied (migration 178 + config):
- Weights 50 sem / **25 skills** / **10 exp** / 10 loc / 5 rec (was 20/15).
- Semantic relevance gate: ranked rows require sem_score >= 10 (sim >= 0.59).
- Display threshold recalibrated 50 -> 45 (config min_match_score + the three
  API Query defaults). Post-retune smoke across all 11 CV-holding users:
  only 1 candidate row cleared 50, 22 cleared 45 (~2 genuine matches/user),
  max 52.9 — the old 50 belonged to the inflated economy.

Follow-ups unchanged from §3: collect dismiss/apply labels for a fitted
retune; fix the semantic band itself (taskType + structured CV summary,
needs planned re-embed); IDF skills weighting.
