# Tenders Pipeline Audit — 2026-07-07

Scope: procurement sources → scraping → LLM extraction → tenders table → API →
business matching → tier gating. Includes salvage review of
`origin/fix/tender-extraction` and fixes applied on
`claude/investigations-ui-fixes-osy3dz`.

Prod snapshot (queried 2026-07-07, project `<SUPABASE_PROJECT_REF>`):

| Metric | Value |
|---|---|
| `tenders` rows | **1** (FQM RFP, closed 2026-02-01, ingested 2026-07-05, unverified) |
| `tender_embeddings` rows | **0** |
| `business_profiles` rows | **0** |
| `procurement_sources` | 127 total / **28 active with tender_url** |
| `tender_ingestion_runs` | 3, **all `failed`** |

So even before scraper quality: matching could never return anything
(no embeddings, no business profiles), and the one tender on display closed
five months before it was scraped.

---

## 1. Pipeline map (code-verified)

```
procurement_sources (migration 127; rows loaded via admin CSV — no seed in repo)
        │
        ├── DAILY PATH (the one that actually runs)
        │   n8n `tender-scraper-daily` (ID ivko8bLBx169xJD7, cron 0 6 * * *)
        │     → GET  /api/v1/admin/procurement-sources/active
        │     → POST /api/v1/admin/tenders/scrape-source/{id}   (batch 5, per source)
        │         apps/backend/app/api/v1/admin_tenders.py::scrape_source
        │         • fetch page → select PDF links → per-PDF ingest_tender_pdf()
        │         • no PDFs found → strip HTML → extract_tenders_via_llm() inline
        │
        ├── BATCH PATH (manual / admin UI)
        │   POST /api/v1/admin/tenders/ingest-pipeline  → BackgroundTasks
        │         app/services/tender_ingestion.py::ingest_tenders_pipeline
        │         • run tracking in tender_ingestion_runs (+ zombie cleanup)
        │         • fetch_pdf_links() → process_pdf() per link
        │
        ├── PDF fetch/link selection: app/services/tender_link_scraper.py
        │     browser UA, TLS-degrade on broken gov certs, Jina reader fallback,
        │     same-site + staleness filter, keyword ranking, cap 10/source
        │
        ├── LLM extraction (two divergent stacks — see finding F11):
        │     pipeline: tender_ingestion.TENDER_LIST_SCHEMA (7 fields) → Gemini
        │     admin:    tender_pdf_extractor._TENDER_SCHEMA (23 fields) → Gemini
        │     both via gemini_direct.generate_json (gemini-2.0-flash, ai_cache,
        │     OpenRouter fallback w/ json_schema + repair)
        │
        ├── Normalisation: tenders_csv.tender_row_to_upsert
        │     (closing-date parsing, ngwee amounts, province canonicalisation)
        │     Dedup: (procuring_entity, reference_number) else (entity, title, closing_date)
        │
        ├── tenders table (122/124) + tender_embeddings (768-dim pgvector)
        │     NOTE: until this branch, ONLY the legacy POST /tenders/ingest wrote
        │     embeddings — no active path did.
        │
        ├── Public/user API: app/api/v1/tenders.py
        │     GET /tenders (list) · GET /tenders/{id} (tier-gated detail)
        │     GET /tenders/{id}/public · /sitemap · GET /tenders/matches
        │
        └── Matching: match_tenders RPC (122, re-shaped in 136)
              40% cosine sim + 30% category-tag + 20% province + 10% created_at recency
              INNER JOIN tender_embeddings — no embedding ⇒ invisible to matching
              Driven by business_profiles (company_bio, industry_tags, operating_provinces)
```

Tier gating: `tender_tier_config` (migration 125, Watcher/Pro/Plus/Elite with
capability flags) is **schema-only** — the code still gates on
`users.subscription_tier != 'free'` (`_is_paid_tier` in tenders.py).

---

## 2. Findings (verified against code)

| # | Sev | Area | Finding | Status |
|---|-----|------|---------|--------|
| F1 | P0 | Scraper | The daily n8n path (`scrape_source`) used its own weak inline fetcher: `ZedApplyTenderBot` UA (Zambian gov/parastatal sites 403 bot UAs), no Jina fallback, no TLS-degrade, regex-only `href=".pdf"` extraction, no same-site/staleness filter. The hardened `tender_link_scraper` existed but was only wired to the rarely-run batch pipeline. This is the primary "scrapers yield nothing" cause that is fixable in code. | **FIXED** |
| F2 | P0 | Matching | No active ingest path wrote `tender_embeddings` (prod: 0 rows). `match_tenders` INNER JOINs that table ⇒ every scraped/CSV/PDF tender is permanently invisible to `/tenders/matches`. | **FIXED** (backfill on ingest; see §4) |
| F3 | P0 | Tier gating | `get_tender_detail` read `user["subscription_tier"]` from `get_current_user()`, which only selects `id, phone, role, last_active_at` ⇒ the key is always absent ⇒ **every user, including paying ones, was gated as free** and could never see contacts/documents they paid for. | **FIXED** (explicit tier+expiry lookup mirroring `matching.py`) |
| F4 | P0 | Ops | The batch pipeline runs inside a FastAPI `BackgroundTasks` on the API dyno. Run 590742ce: heartbeat stopped at 10:16, zombie-cleanup marked it failed — the process died mid-run. 3/3 prod runs failed this way. A 28-source × (download+LLM) run doesn't survive free-tier restarts. | REPORTED — keep the n8n per-source path as the canonical daily driver (it already survives restarts); use ingest-pipeline only for supervised manual runs |
| F5 | P0 | Source data | Several of the 28 active `tender_url`s can never yield Zambian tender PDFs: homepages ("allianceca.org"), generic "work-with-us" pages (CARE, CRS, Plan), an Irish vacancies page (Self Help Africa), and global portals not filtered to Zambia (UNICEF/UNHCR/WFP/MCC). No scraper fixes this — the rows need curation. | REPORTED — see §5 per-portal plan |
| F6 | P1 | Moderation | Re-scrape overwrote admin moderation: a tender an admin deactivated or marked fraudulent was re-published as `is_active=true, unverified` next time the same PDF was seen (both `_upsert_ingested_tender` and the `scrape_source`→`_upsert_tender` path). | **FIXED** (salvage bffecc9 + extension to the admin path) |
| F7 | P1 | Extraction | `process_pdf` had no closed-date guard — evidence: the lone prod tender closed 2026-02-01, ingested 2026-07-05 and shown as active. The admin inline-HTML path already had a 30-day guard; the pipeline didn't. | **FIXED** (shared 30-day stale guard) |
| F8 | P1 | Security/Display | `GET /tenders` (public) and `GET /tenders/{id}` (any authed user) leaked `suspicious`/`fraudulent` rows. Code comments claimed "RLS already hides" them, but the backend uses the **service_role key which bypasses RLS** (migration 124's policy protects only anon/authenticated PostgREST callers). Detail also returned `is_active=false` rows. | **FIXED** (explicit exclusion in list; 404 for non-admins in detail) |
| F9 | P1 | Scraper | `_YEAR_RE` without digit boundaries: `?id=12019345` parses as year 2019 ⇒ live tender links silently dropped as stale. | **FIXED** (salvage bffecc9) |
| F10 | P1 | Matching | `match_tenders` scoring flaws: (a) `t.category = ANY(p_industry_tags)` compares procurement categories ("Goods", "Works", "Consulting Services") against business industry tags ("Construction", "ICT") — the 30% weight essentially never fires; should match `sector` (added in 124) and/or category. (b) 10% recency uses `created_at` age, not closing-date urgency. (c) province is exact-text match — no alias handling. (d) no authenticity filter — fraudulent tenders can be "matched" (service_role bypasses RLS in RPC too). Threshold 0.40 vs untuned corpus is a guess. | REPORTED — needs migration ≥181 (RPC change), proposal in §6 |
| F11 | P1 | Extraction | Two divergent LLM extraction stacks: pipeline schema extracts only 7 fields (no `sector`, no contacts, no financials, no eligibility) while the admin `tender_pdf_extractor` schema extracts 23. Pipeline-ingested rows have `sector=NULL` ⇒ the frontend sector filter and any sector-based matching never see them. | REPORTED — converge on the rich schema (§6) |
| F12 | P1 | API | `include_inactive=true` on public `GET /tenders` is documented "admin-only knob" but has **no auth check** — anyone can list deactivated tenders. Flagged (suspicious/fraudulent) rows no longer leak after F8's fix; inactive-but-clean rows still do when the flag is passed. | PARTIAL — residual: enforce admin on the flag (needs OpenAPI note, see §7) |
| F13 | P2 | Tier gating | `tender_tier_config` capability flags (`can_view_contacts`, `can_view_documents`, `can_view_eligibility_criteria`, `can_view_evaluation_criteria`, `can_view_unverified`, `daily_match_alerts_cap`) are entirely unwired; gate is a binary free/paid check and `can_view_unverified` (free users should only see `verified`) is not enforced anywhere. | REPORTED |
| F14 | P2 | Display | Default list ordering is `closing_date ASC` with no lower bound ⇒ already-closed tenders sort **first** unless the client passes `closing_within_days`. Frontend renders closed badges, but a market-grade default is "open tenders first". | REPORTED |
| F15 | P2 | Extraction | Inline-HTML fallback sets `procuring_entity = source.name` (wrong when a portal lists third-party tenders) and `category="General"`; contact emails are not validated against source text (the jobs side has `apply_email_guard` for exactly this LLM-hallucination class). | REPORTED |
| F16 | P2 | Moderation | Admin CSV import (`import_tenders_csv`) still overwrites moderation fields on update — **deliberate** (admins curate `Authenticity Status` in the CSV), documented in `_upsert_tender_sync`'s docstring. | BY DESIGN |
| F17 | P2 | Cost | `process_pdf` mirrors the PDF to storage before extraction/dedup, and re-uploads are only deduped by content hash; a nightly re-scrape of unchanged PDFs still costs downloads. `ai_cache` (added earlier) protects the LLM spend; consider ETag/If-Modified-Since on downloads. | REPORTED |

---

## 3. Salvage review — `origin/fix/tender-extraction` (5 commits)

Branch base `f4ba039` is far behind master; most of it landed via other PRs.

| Commit | Change | Decision |
|---|---|---|
| `9022e78` scope PDF link extraction, surface swallowed errors, harden fetch + LLM fallback | Split `tender_link_scraper.py` out of `tender_ingestion.py`; browser UA + TLS degrade + Jina fallback; same-site/staleness/keyword selection; `(links, error)` tuple + error accounting in the pipeline; `gemini_direct` json_schema response_format + `_coerce_json_object` repair | **Superseded — already on master** (verified: current `tender_link_scraper.py`, `tender_ingestion.py`, `gemini_direct.py` contain all of it, incl. the OpenRouter schema fallback and bare-array wrap) |
| `c924713` merge master | — | No-op |
| `bffecc9` preserve admin moderation on re-scrape; year regex digit boundaries | (a) strip `is_active`/`authenticity_*`/`procuring_entity_verified` from UPDATE payloads in `_upsert_ingested_tender`; (b) `_YEAR_RE` → `(?<!\d)(?:19|20)\d{2}(?!\d)`; + tests | **NOT on master — re-applied manually** (cherry-pick conflicted: `_upsert_ingested_tender` signature has since changed for the embedding backfill). Also **extended** to the daily-cron path (`_upsert_tender_sync(preserve_moderation=...)` in `admin_tenders.py`), which had the same bug and actually runs nightly. Salvage tests re-added, adapted to the new tuple return. |
| `79fcd7e` merge origin branch | — | No-op |
| `7dc3dd0` reconcile merge — drop duplicated inline fetch_pdf_links/download_pdf | Removed a stale duplicate of the fetchers inside `tender_ingestion.py` | **Superseded for that file** (master has no duplicate there), but the *same disease* lived on in `admin_tenders.scrape_source`'s inline fetcher — applied the commit's intent there by switching it to the shared `tender_link_scraper` (see F1). |

---

## 4. Fixes applied on this branch (all code-only, tested)

| File | Change |
|---|---|
| `apps/backend/app/services/tender_link_scraper.py` | `_YEAR_RE` digit boundaries (F9, salvage) |
| `apps/backend/app/services/tender_ingestion.py` | `_upsert_ingested_tender` preserves admin moderation on UPDATE and returns `(action, tender_id)` (F6, salvage); 30-day stale-closing-date guard in `process_pdf` (F7); embedding backfill via `ensure_tender_embedding` after each upsert (F2); `_ADMIN_MODERATION_FIELDS` + `STALE_CLOSED_DAYS` constants |
| `apps/backend/app/services/tender_embeddings.py` | **NEW** — `ensure_tender_embedding(supabase, tender_id, tender)`: creates the `tender_embeddings` row `match_tenders` requires, skips when present, never raises (best-effort; retried next run) (F2) |
| `apps/backend/app/api/v1/admin_tenders.py` | `scrape_source` now fetches via the shared hardened scraper (browser UA, TLS degrade, Jina fallback) and selects links with `select_pdf_links` (same-site + staleness + ranking) (F1); `_upsert_tender_sync(..., preserve_moderation=)` — used by `ingest_tender_pdf` when the admin didn't explicitly set authenticity, and always by the inline scrape path (F6); embedding backfill in both `ingest_tender_pdf` and the inline path (F2) |
| `apps/backend/app/api/v1/tenders.py` | List always excludes `suspicious`/`fraudulent` (service_role bypasses RLS) (F8); detail 404s inactive/flagged rows for non-admins (F8); `_fetch_tier_fields()` reads `subscription_tier` + `subscription_expires_at` from `users` (expired ⇒ free), so paid users actually get paid-tier detail (F3) |
| Tests | `test_tender_link_scraper.py` (+digit-boundary case), `test_tender_ingestion_bugs_p.py` (+moderation preservation ×2, +stale-skip/embedding-backfill), `test_tender_embeddings.py` (**new**, 4 cases), `test_tenders.py` (+detail gating ×6 incl. paid/expired/fraudulent/admin, +list smoke) |

Test results: `python -m pytest tests/ -q -k "tender"` → **53 passed**.
Full suite: **1701 passed** (7m03s). Nothing else regressed.

Not verified end-to-end from this sandbox: outbound egress is blocked
(proxy 403 to the portals), so the fetch-path improvements are unit-tested
but not run against the live sites. First smoke after deploy:
`POST /api/v1/admin/tenders/scrape-source/{id}` for REA/ZRA and read `errors[]`.

---

## 5. Per-portal scraper rework plan (28 active sources)

Classification is from URL/platform structure and portal knowledge — **not
runtime-verified** (egress blocked here). Verify each with one
`scrape-source` call after deploy; the response now surfaces real fetch errors.

### Group A — HTML pages with direct PDF links (current scraper should now work)
Technique: existing `tender_link_scraper` (browser UA + Jina fallback). Worth
keeping active; expected to be the first wins after the F1 fix.

| Source | URL | Note |
|---|---|---|
| Rural Electrification Authority (p10) | rea.org.zm/document-category/tenders/ | WP download listing — ideal shape |
| Zambia Revenue Authority (p10) | zra.org.zm/tenders/ | WP tenders page |
| Energy Regulation Board (p9) | erb.org.zm/category/procurement | WP category |
| Mopani Copper Mines (p10) | mopani.com.zm/commercial/ | corporate WP |
| ZCCM-IH (p9) | zccm-ih.com.zm/procurement/ | corporate WP |
| Zambezi River Authority (p9) | zambezira.org/opportunities/tenders | HTML list |
| DBZ (p9) | dbz.co.zm/opportunities | HTML list |
| CHAZ (p9) | chaz.org.zm/opportunities | HTML list |
| First Quantum (p10) | first-quantum.com/suppliers/… | produced the only prod tender — works; PDFs under wp-content |
| Lubambe (p9) | lubambe.com/sustainability/zambian-supplier-environment | HTML, occasional PDFs |

### Group B — JS-rendered / portal software (needs XHR reverse-engineering, Playwright last resort)
Technique per source: open devtools, find the JSON/XHR the SPA calls, hit it
directly from a scheduled n8n workflow (or GitHub Action) and POST rows to
`/api/v1/tenders/ingest` (which writes embeddings). Do **not** run Playwright
inside the FastAPI dyno (memory + $30/mo budget); run it in n8n/CI if truly needed.

| Source | URL | Note |
|---|---|---|
| **ZPPA e-GP (p10)** | eprocure.zppa.org.zm | The central authority — highest value single integration. e-GP portals normally expose an unauthenticated "open tenders" search endpoint; reverse-engineer that first. |
| ZESCO (p10) | zesco.co.zm/business/tenders | JS-heavy corporate site |
| Zamtel (p9) | zamtel.co.zm/business/tenders | JS-heavy corporate site |
| Barrick Lumwana (p10) | barrick.com/…/default.aspx | ASP.NET investor site; tenders likely via supplier portal — may belong in Group D |

### Group C — aggregator portals with detail pages, not PDFs (needs 2-level adapters + Zambia filter)
The PDF-link approach finds nothing here **by design** — list pages link to
HTML notice pages. Each needs a small adapter: list → filter country=Zambia →
detail parse → POST `/tenders/ingest`.

| Source | URL | Note |
|---|---|---|
| UNDP (p10) | procurement-notices.undp.org | Structured notice board, country-filterable — best ROI in this group |
| World Bank (p10) | projects.worldbank.org/…/procurement | Public procurement API exists (`search.worldbank.org`) |
| WFP (p10) | wfp.org/procurement | Global page; Zambia tenders sporadic |
| UNICEF (p9) | unicef.org/supply/tenders | Global page |
| UNHCR (p9) | unhcr.org/procurement | Global page; via UNGM mostly |
| MCC (p9) | mcc.gov/business/procurements | US federal-style listings; Zambia compact-specific |
| World Vision (p9) | wvi.org/work-with-us/suppliers | Generic supplier page |
| SNV (p9) | snv.org/opportunities | Mixed jobs/procurement |

### Group D — wrong or unusable URLs (fix the data, not the code)
Admin action: re-point `tender_url` to each org's actual Zambia
tender/procurement page, or set `is_active=false` / clear `tender_url`.

| Source | URL | Problem |
|---|---|---|
| Alliance for Community Action (p8) | allianceca.org | Homepage |
| CARE International (p8) | care.org/work-with-us | Careers page, global |
| Catholic Relief Services (p8) | crs.org/about/partner-with-us | Partnership marketing page |
| Plan International (p8) | plan-international.org/work-with-us | Careers page, global |
| Self Help Africa (p8) | selfhelpafrica.org/ie/vacancies | **Irish vacancies page** |
| Zambia Breweries (p7) | zambiabreweriesplc.com/opportunities | Likely careers |

**Build order:** 1) redeploy + smoke Group A (near-free wins), 2) ZPPA e-GP
adapter (the market-defining source), 3) UNDP + World Bank adapters,
4) data-fix Group D, 5) ZESCO/Zamtel XHR adapters, 6) revisit mining portals.
Also consider new sources from ROADMAP_2026_Q3 §1: Government Gazette, daily
newspapers' tender sections.

---

## 6. Roadmap to "market-grade" tender display + matching (prioritized)

1. **Deploy this branch; smoke Group A sources** via `scrape-source` and the
   admin health tile; confirm rows + embeddings appear. (Everything else is
   moot until tenders flow.)
2. **Curate `procurement_sources`** (Group D re-pointing; deactivate dead rows;
   the other 99 inactive rows are a lead list — activate as adapters exist).
3. **Unify extraction on the rich schema** (`tender_pdf_extractor._TENDER_SCHEMA`)
   for the batch pipeline too: brings `sector`, financials, contacts,
   eligibility into scraped rows (F11). Add an email-in-source-text guard
   mirroring `apply_email_guard` (F15).
4. **`match_tenders` v2 (new migration ≥181** — 179/180 were just taken):
   - `(t.sector = ANY(p_industry_tags) OR t.category = ANY(p_industry_tags))`
   - urgency term from `closing_date` proximity instead of `created_at` age
   - `AND t.authenticity_status NOT IN ('suspicious','fraudulent')`
   - keep the additive card-field return shape from 136
   - move `_TENDER_MATCH_SIMILARITY_FLOOR` to Settings once there's corpus to tune on
5. **Wire `tender_tier_config` capability flags** into detail gating
   (`can_view_contacts/documents/eligibility/evaluation`) and enforce
   `can_view_unverified` on list/matches for free tier; hook `daily_match_alerts_cap`
   into a WhatsApp tender digest (the delivery rails already exist for jobs).
6. **Business-profile activation:** 0 profiles ⇒ 0 possible matches. Prompt
   business-type users through `/settings/business-profile` on first tender view;
   consider deriving a starter profile from CV/company data.
7. **Ops hardening:** keep n8n per-source as the daily driver; keep
   `ingest-pipeline` for manual runs; per-source last-success/last-error columns
   on `procurement_sources` surfaced in the admin health tiles (pattern already
   exists for scrape_targets, AUDIT_2026_07_03 §1.5).
8. **Display polish:** default list to `closing_date >= today` with a separate
   "recently closed" section (F14); enforce admin on `include_inactive` (F12);
   verification-queue SLA so tenders don't sit `unverified` (free tier is
   supposed to see only `verified` — today that would show an empty list).

---

## 7. OpenAPI changes needed (not edited here — another agent owns `docs/openapi.yaml`)

- `GET /api/v1/tenders` (op `list_tenders_…`): note that `suspicious`/`fraudulent`
  rows are always excluded server-side; `authenticity_status` filter values
  effectively `verified|unverified`; decide + document `include_inactive`
  (currently unauthenticated — should be admin-gated, F12).
- `GET /api/v1/tenders/{tender_id}`: document 404 for inactive or
  suspicious/fraudulent tenders for non-admin callers; clarify `tier_gated`
  reflects `users.subscription_tier` with expiry (expired ⇒ gated).
- `GET /api/v1/tenders/matches`: response schema is currently an untyped array;
  document the RPC row shape (tender_id, procuring_entity, title, similarity,
  final_score, category, province, closing_date, requirements, source_url).
- `POST /api/v1/admin/tenders/scrape-source/{source_id}`: description should
  mention hardened fetch (browser UA, TLS degrade, Jina fallback) and
  same-site/staleness link selection; response shape unchanged.

---

## Appendix — evidence pointers

- Weak daily fetcher (pre-fix): `apps/backend/app/api/v1/admin_tenders.py::scrape_source` (git history, `ZedApplyTenderBot` UA); n8n export `infra/n8n/tender_scraper_daily.json` (calls `scrape-source`, not `ingest-pipeline` — STATUS_REPORT_2026_07_02 described the older wiring).
- Missing embeddings: only writer was `app/api/v1/tenders.py::ingest_tenders` (steps 3–5); `match_tenders` JOIN in `infra/supabase/migrations/122/136`.
- Tier-gate bug: `app/core/deps.py::get_current_user` select list vs `_is_paid_tier` in `app/api/v1/tenders.py`.
- RLS-bypass: `app/core/config.py` (`supabase_key: str  # service_role key for backend`) + `infra/supabase/migrations/124` §9.
- Stale ingest evidence: prod tender `a26f8712…` (closing 2026-02-01, created 2026-07-05).
- Failed runs: `tender_ingestion_runs` (heartbeat stops ⇒ zombie-cleanup marks failed).
