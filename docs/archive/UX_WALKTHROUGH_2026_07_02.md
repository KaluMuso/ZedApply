# UX Walkthrough — 2026-07-02

Full user-path walkthrough of https://www.zedapply.com performed via browser automation (Claude in Chrome), desktop viewport ~1536px plus a 375px mobile-layout sweep. Signed-in paths used a test account on the **Super Standard** tier (credentials withheld; personal details redacted throughout).

**Methodology notes**
- Network tab monitored on every path (API status codes recorded below).
- Mobile checks done at 375px via same-origin iframe emulation (window resize was blocked by the host OS display scaling); horizontal-overflow measured programmatically.
- Time-on-page figures are wall-clock observations from automation waits, ±1–2s.
- Screenshots were captured at every step inside the browser session; several key captures contain the test account's real name/phone/email, so raw images are intentionally **not** committed to the repo. Screenshot IDs are listed per path so they can be pulled from the session transcript if needed.
- `STATUS_REPORT_2026_07_02.md` referenced in the brief does not exist at repo root (or anywhere in git history) — the walkthrough proceeded without the §13 scorecard.

---

## Summary — 3 biggest UX blockers (ranked)

### 1. (P0) The core matching loop is a dead end
Test account state: CV uploaded ("70 skills extracted"), profile 82% complete, 300 open roles in the jobs feed, top-tier plan. Yet:
- `/matches` shows **0 matches**, "Last refreshed **8 days ago**".
- Clicking **Refresh matches** → `POST /api/v1/matches/refresh` returns **200**, toast says *"Your queue is up to date with the latest nightly batch"* — and nothing changes. The "last refreshed" stamp doesn't update, the queue stays empty.
- The empty state says *"Upload your CV to get started"* — wrong advice for a user whose CV is already uploaded and parsed.

A paying user in this state has no path forward and no explanation. The success-shaped toast ("up to date") actively gaslights: the system reports health while delivering nothing. This is the product's headline promise ("Every job gets a 0–100 score from your CV") failing silently.

### 2. (P0) Employers directory is down — `GET /api/v1/companies` returns 503
`/companies` renders a server-error banner ("Our servers are temporarily unavailable") **and simultaneously** a second, contradictory empty state ("No employers match these filters. Try removing the industry or province filter") — with no filters applied. The 503 also fires as a prefetch from the landing-page footer link. Company **detail** pages still work when reached by direct slug (e.g. `/companies/zanaco` renders fully), so only the list API is broken — but since the directory is the only navigation into company pages, the whole Path 6 journey is dead. Intermittent 503s were also observed once on `GET /api/v1/jobs`.

### 3. (P0, known-degraded) Tenders inventory is empty, and the B2B funnel can't complete
`/tenders` shows "0 tenders" (empty-state copy is actually good). `/tenders/matches` correctly routes new users to business-profile setup, and `/settings/business-profile` is a well-built form — but with zero tenders in inventory, a business that completes setup will land back on an empty matches page with no expectation-setting ("we'll WhatsApp you when tenders matching your profile arrive" is never promised). The funnel invites effort it cannot reward. Recorded per the brief: the path works mechanically; the inventory gap is the blocker.

---

## Path-by-path notes

### Path 1 — Anonymous: landing → pricing → sign up → OTP → dashboard
Screenshots: `ss_7693vkytj`, `ss_3813kuj0t`, `ss_9925bbva3`, `ss_0402u3xrt`, `ss_5326k96cn`, `ss_66482v9hi`, `ss_04208kef8`, `ss_8555gswyj`.

- **Landing** (~3s to content): strong hero, clear value prop, "Four steps. One coffee." section is charming. First screenshot after navigation rendered a fully black frame for ~2–3s before paint — likely heavy hydration.
- **Landing pricing section**: shows Free / Starter K125 (**POPULAR**) / Starter Annual K1050 (**POPULAR**) / Professional K250. Two identical "POPULAR" badges, two cards that are the same plan at different billing cycles, and **no Super Standard** — while `/pricing` shows Free / Starter / Professional / Super Standard K500 with a single "Most Popular" badge. The two pricing surfaces disagree on the lineup.
- **/pricing** (~2s): clean. Good trust copy (MTN/Airtel/Lenco, ZMW). Promo banner ("First month: 50% off…") is clear. "Super Standard" as the name of the *top* tier reads oddly — "Standard" signals mid-tier.
- **Auth page** (`/auth?next=/matches`): reached via "Get started".
  - Left panel promises *"no email, no password to forget"* — the form then **requires an email address**. Direct copy/product contradiction.
  - Hero says the code goes *"to your WhatsApp"*; the form's delivery toggle defaults to **"Email (default)"**. Another contradiction.
  - Kicker says **"WELCOME BACK"** to a first-time visitor who clicked "Get started".
  - Step indicator "STEP 01 / 02" is good; security reassurance line with "Security overview" link is good.
- **OTP → dashboard**: completed by the account owner (automation does not enter auth codes). Post-login redirect lands on `/matches` — see blocker #1: the first thing a new session sees is "Here are your **top matches**. **0 roles** scored against your CV."

### Path 2 — Jobs: /jobs → filter by province → job detail → apply
Screenshots: `ss_9052f4ksv`, `ss_15414quh3`, `ss_2765frvy3`, `ss_3235opbp6`, `ss_31698eq4n`.

- `/jobs` took **~8s** to populate; during load the headline renders literally **"0 open roles"** before flipping to "300 open roles". A skeleton or "Loading roles…" should hold that slot — "0" reads as a dead marketplace and invites an instant bounce.
- **No province filter exists** — the location dropdown offers 8 cities + Remote (Lusaka, Kitwe, Ndola, Livingstone, Kabwe, Chipata, Solwezi, Kasama). The brief's "filter by province" task is impossible on jobs; meanwhile **tenders has a full 10-province filter**. Inconsistent geographic model between the two verticals.
- Filtering by Lusaka works (URL becomes `?location=Lusaka`, count updates to 164), but the kicker above the count still reads **"ALL JOBS ACROSS ZAMBIA"**.
- **Job detail** (Warehouse Manager at Metal Grid Investments): loads fast, rich structured data (JobPosting JSON-LD), skills chips, share row, good hierarchy. The right-hand match-score panel initially shows an indefinite skeleton before resolving to "No match score yet — run matching from your dashboard" (which, per blocker #1, doesn't work).
- **Apply**: the big green **"Apply now"** button does not apply to anything — it opens a **"How to apply"** modal exposing the employer's advertising email plus a copyable email template. The mechanism is honest and locally appropriate (many Zambian employers accept email only), but the label oversells; users primed for one-click apply will be confused about whether anything was sent. "How to apply" or "Get application details" would set expectations correctly.

### Path 3 — Matches: tailor CV for a match
Screenshots: `ss_1142fsv4z`, `ss_3951brleo`, `ss_120258aa5`, `ss_4720hy721`.

- With 0 matches (blocker #1) there is no match card to tailor from; the action was exercised from the job-detail page's **"Tailored CV"** button instead.
- During page load the buttons briefly render with a purple "· Professional" tier tag, which disappears once the user's Super tier resolves — a tier-gating flash. **Tier-gating itself could not be tested** (account already top-tier), as anticipated in the brief.
- Clicking **Tailored CV** navigates to `/profile/cv-builder?jobId=…&jobTitle=Warehouse%20Manager&company=…` — a **manual CV builder** pre-filled with the user's existing CV. Heading says "Tailored CV for Warehouse Manager at Metal Grid Investments", but the content shows **no evidence of AI tailoring**: the professional summary still opens with "results-oriented Senior Economist…" for a warehouse-management role. The booster card promised *"AI-tailor your CV for this exact job in 60 seconds"*; what the user gets is an editor and homework. Either the AI pass silently failed or it never runs on this route — either way the promise/delivery gap is stark.
- The CV preview also surfaces **PDF-extraction artifacts** verbatim: "develop ment", "results -oriented", "utilizin g". These would go out on a generated PDF.
- Job-detail pages show the **pay-per-use Booster cards (Tailored CV K20, Cover Letter K15, Interview Prep K40) to a Super user whose plan already includes these features** — inviting a double payment.

### Path 4 — Profile: upload CV → run analysis → preferences → CV template picker
Screenshots: `ss_6071cbrul`, `ss_7258pys4p`, `ss_2102kkzj2`, `ss_29291ko8s`, `ss_4674qybq1`, `ss_8896nk6pb`, `ss_4639r66ie`.

- `/profile` shows a **5–7s skeleton** before content. CV state was already "uploaded, 70 skills extracted" with a Replace button (re-upload not exercised to preserve test state).
- Profile completeness widget (82%, "3 remaining" with per-item point values) is genuinely good.
- **Preferences tab**: solid structure (career background, target roles 3/10, collapsible salary/work-arrangement/languages sections). Salary microcopy "Leave blank if you'd rather not say" is excellent. **No visible Save button or saved-state confirmation** anywhere on the tab — users can't tell if edits persisted.
- **CV Analysis tab**: "Run analysis" completed in ~15–20s and rendered scores (Overall 75, Skills 85, Format 60, Impact 70) with concrete strengths — one of the strongest features seen. No progress indicator during the run beyond the button state, and the browser froze visibly during processing (see Performance, below).
- **CV Generator tab**: tabbed builder (Basics → … → Review) with live preview and Download PDF. Loads real CV data. Good.
- **/profile/cv-style**: template picker (Classic / Modern) + photo upload with a smart Zambia-specific note about photo conventions and a "Show photo on CV" toggle. **Severe contrast problem**: template descriptions, the photo explainer paragraph, and the "Back to Profile" link render in barely-legible grey-on-dark — the explanatory copy is effectively invisible.

### Path 5 — Tenders: /tenders → /tenders/matches → business-profile setup → back
Screenshots: `ss_98034l3ap`, `ss_15784mgwa`, `ss_4538lsvv0`, `ss_1208rur1p`.

- `/tenders`: **0 tenders** (known-degraded). Filters are well-designed (province, sector, verification status, closing-within chips). Empty-state copy is honest and routes to AI matching. Good bones, no inventory.
- `/tenders/matches`: correct progressive-disclosure empty state → "Set up business profile". **Visual inconsistency**: this page uses a different layout language from the rest of the app — full-bleed, left-edge-hugging content, different heading typography. Feels like a different product.
- `/settings/business-profile`: strong form (name, phone with WhatsApp-alerts rationale, 10-province chips, 17 sector chips capped at 20, optional description). Two issues:
  - The settings shell around it is wrong: page header reads "Your preferences — Contact details and profile basics" and the sidebar highlights **Account**; there is **no "Business profile" item in the settings nav**, so the page is unreachable except via the tenders funnel deep-link.
  - Submitting empty relies on **native browser validation only** (3 invalid fields, tooltip on the first) — no inline error styling, no error summary, no toast. Tooltip-blind users just see a page that scrolled.
- Returning to `/tenders/matches` unchanged (profile intentionally not saved — no real business data to enter).

### Path 6 — Companies: /companies → /companies/{slug} → job from company page
Screenshots: `ss_51339fwy5`, `ss_9831glldb`.

- `/companies`: **broken** — see blocker #2 (`/api/v1/companies?limit=24` → 503, double contradictory empty states).
- Direct slug `/companies/zanaco` works: rich profile (industry, size, provinces, hiring frequency, application channel, socials, Organization JSON-LD). A guessed slug (`/companies/metal-grid-investments`) produces a graceful, well-worded not-found card.
- "Click a job from company page" impossible: Zanaco lists **0 open roles**, and the broken directory prevents finding a company that has roles. Note the disconnect: jobs exist for companies (Metal Grid's Warehouse Manager) that have **no company page**, while the flagship company page has no jobs — the job⇄company linkage looks unpopulated in both directions.
- Naming inconsistency: nav/footer say "Companies"; the page titles itself **"Employers"** (browser title "Employers - Zed Apply").

### Path 7 — Internships
Screenshot: `ss_74867aaez`.

- **Wired and working**: `/internships` renders a breadcrumbed landing ("Internships in Zambia") wrapping the jobs list pre-filtered to `employment_type=internship`, with real cards (some with salary ranges, e.g. K2,500–K3,500). 
- Inherits the jobs-list bugs: **"0 open roles" flash** during load, and the **"ALL JOBS ACROSS ZAMBIA" kicker** sitting directly under the "Internships in Zambia" heading — two headings claiming different scopes.

### Path 8 — Pricing: attempt a paid upgrade
Screenshots: `ss_61393168i`, `ss_78123xnue`, `ss_1561xp0dz`.

- Signed in as Super Standard, `/pricing` offers only **"Downgrade to Free / Starter / Professional"** and "Current plan". **An upgrade checkout cannot be reached from this account**, so the Lenco gateway handoff went untested (also: downgrade buttons were deliberately not clicked — risk of instantly changing the test account's plan, and the brief forbade completing payment flows).
- Emphasis bug: for a top-tier user, the page's single most prominent element is a **large orange "Downgrade to Starter"** button on the "Most Popular" card — the visual system is steering the highest-value customer toward downgrade.
- `/settings/billing` findings:
  - "To move to a lower paid tier, cancel at period end then choose a new plan on pricing" — a manual two-step where the pricing page shows one-click downgrade buttons; the two surfaces disagree about how plan changes work.
  - **Invoices table shows 4 booster invoices "Pending" since 14 Jun 2026** (K40, K40, K15, K20) with no action available, alongside **"No payment on file"** for an account on an active K500/mo plan. Whether test-data or reconciliation lag, the presentation is alarming — "Pending" 18 days with no explanation or pay-now action.

### Path 9 — Settings → logout
Screenshots: `ss_9028w5zk1`, `ss_32675wvqi`.

- `/settings` redirects to `/settings/account` — clean layout (Account / Notifications / Job preferences / Billing / Privacy & data / Danger zone). Contact details, language/currency/timezone all present. "Loading account…" plain-text flash for ~2–4s before content.
- The avatar dropdown is well-organized (grouped: Engagement / Notifications / Career data / Account). It includes an **"Admin"** item — presumed role-appropriate for this account, but worth verifying it is server-gated, not just menu-gated.
- **Sign out is unreliable (P1)**: two separate clicks on "Sign out" (once via accessibility ref, once after re-opening the menu) produced no navigation, no network call, no session change. The **third** attempt worked, followed by a multi-second delay before redirect to `/auth?next=/settings/account`. Once signed out, protected content correctly disappears (no data leak).

### Mobile (375px) sweep
- **No horizontal overflow** on any of: `/`, `/pricing`, `/auth`, `/jobs`, `/tenders`, `/companies`, `/internships`, `/about`, `/contact` (scrollWidth == clientWidth on all).
- Hamburger menu present; hero, CTAs, and cards stack correctly on the landing page.

### Performance & stability (cross-cutting)
- Repeated renderer stalls: screenshot capture via DevTools protocol timed out (30s) at least **7 times** during the session — after scrolls, after CV analysis, during CV-builder load, after sign-out — indicating heavy main-thread work/animation jank. On low-end Android devices (the Zambian majority), these stalls will be felt directly.
- `GET /api/v1/bwana/public-config` is fetched **~12 times** during a single landing-page session — needs client-side caching/dedupe.
- Jobs list ~8s, profile ~5–7s, settings account ~2–4s to content. All above comfortable thresholds on fast wifi; will be worse on 3G.

---

## Consolidated fix list

### P0 — blocks core value
| # | Issue | Suggested one-line fix |
|---|-------|------------------------|
| 1 | Match refresh returns success but queue stays 0 and "last refreshed" never updates (CV + 300 jobs present) | Fix the refresh pipeline server-side; make the toast reflect actual outcome (n new matches / 0 found because X). |
| 2 | `/matches` empty state says "Upload your CV" even when a CV is uploaded | Branch the empty state on CV presence: point CV-holders to refresh/preferences instead. |
| 3 | `GET /api/v1/companies` 503 → Employers directory down | Fix/restart the companies endpoint; add alerting on 5xx rates for it. |
| 4 | `/companies` shows server-error banner AND "no employers match these filters" simultaneously | Suppress the filter empty-state when the fetch failed; show only the error + retry button. |
| 5 | Tenders inventory empty while funnel invites business-profile setup | Set expectations in the funnel ("we'll alert you on WhatsApp when matching tenders arrive") until ingestion recovers. |
| 6 | Intermittent 503 on `GET /api/v1/jobs` | Add retry-with-backoff client-side and investigate upstream (shares infra with #3?). |

### P1 — major friction / trust damage
| # | Issue | Suggested one-line fix |
|---|-------|------------------------|
| 7 | Sign out needs multiple clicks before it works, then a long silent delay | Debug the sign-out handler (likely a dropdown-dismiss swallowing the first click); add immediate loading feedback. |
| 8 | "0 open roles" renders during load on /jobs and /internships | Hold a skeleton/spinner in the count slot until data resolves; never render a literal zero while fetching. |
| 9 | Post-login "Here are your top matches" over "0 roles scored" | Swap the headline for a getting-started variant when count is 0. |
| 10 | Landing pricing ≠ /pricing (Starter-Annual card + double POPULAR badges vs Super Standard tier) | Drive both surfaces from one plans config; one "Most Popular" badge; same 4 tiers everywhere. |
| 11 | "Apply now" opens instructions, doesn't apply | Relabel to "How to apply" (or genuinely submit where a channel supports it). |
| 12 | "Tailored CV" opens a manual builder with no AI tailoring applied | Run (or fix) the AI-tailor pass on entry, show a "tailoring…" progress state, and diff what changed; otherwise rename the button. |
| 13 | Top-tier users see pay-per-use Booster cards for features their plan includes | Hide/replace boosters with "Included in your plan" when tier covers them. |
| 14 | Pricing page's dominant CTA for top-tier users is an orange "Downgrade to Starter" | De-emphasize downgrade buttons (ghost style); highlight "Current plan" instead. |
| 15 | Billing: invoices "Pending" for 18 days + "No payment on file" on an active paid plan | Reconcile invoice states; explain "Pending" inline; hide the payment-method warning for comped/manual accounts. |
| 16 | Renderer stalls/jank throughout (7+ multi-second freezes observed) | Profile main-thread work; reduce animation cost and defer heavy hydration. |
| 17 | CV preview/PDF contains extraction artifacts ("develop ment", "results -oriented") | Post-process parsed CV text (de-hyphenate, collapse split words) before display/generation. |
| 18 | Business profile page unreachable from settings nav, wrong header/sidebar state | Add "Business profile" to the settings sidebar and give the page its own header. |

### P2 — polish / microcopy
| # | Issue | Suggested one-line fix |
|---|-------|------------------------|
| 19 | Auth: "no email…to forget" beside a required email field; "code to your WhatsApp" vs "Email (default)" toggle; "WELCOME BACK" for new users | Rewrite panel copy to match the real flow; kicker "Welcome" or context-dependent. |
| 20 | Jobs has city-only filter; tenders has provinces | Adopt one geographic model (province → optional city) across both. |
| 21 | "ALL JOBS ACROSS ZAMBIA" kicker persists under location filters and on Internships | Make the kicker reflect active scope ("Jobs in Lusaka", "Internships"). |
| 22 | "Companies" (nav) vs "Employers" (page) naming split | Pick one term for nav, page H1, and title tag. |
| 23 | /profile/cv-style: template descriptions & photo explainer nearly invisible (contrast) | Raise text color to ≥ WCAG AA (4.5:1) for all explanatory copy. |
| 24 | Preferences tab has no save confirmation | Add autosave "Saved ✓" feedback or an explicit Save button per section. |
| 25 | Business-profile empty submit shows only native tooltips | Add inline field errors + scroll-to-first-error. |
| 26 | "Super Standard" reads as mid-tier name for the top tier | Consider "Super" / "Premium" / "Pro Max" naming. |
| 27 | Company page with 0 roles is a dead end | Link to related-industry jobs or "get alerts for this employer". |
| 28 | `public-config` fetched ~12× per page load | Memoize in a client singleton/SWR with long TTL. |
| 29 | Landing page: large empty black band above the footer | Trim the spacer/section padding at the page tail. |
| 30 | Plan-change guidance conflicts (billing says cancel-then-choose; pricing shows one-click downgrade) | Align both surfaces on one plan-change mechanism. |
| 31 | Avatar menu shows "Admin" entry | Confirm the item (and the route) are role-gated server-side. |
| 32 | Match-refresh toast "up to date with latest nightly batch" beside "Last refreshed 8 days ago" | Update the timestamp on refresh and reword the toast to state the actual result. |

---

## Screenshots

Screenshots were captured at every step (IDs referenced inline per path, e.g. `ss_9052f4ksv`). They are **not committed** to the repository because several frames contain the test account's personal details (name, phone number, email, referral code), which the brief requires withholding. The capture IDs map to the browser-session transcript; a sanitized export can be produced on request by re-running the walkthrough with a scrubbed account.

Key frames for the three blockers:
- Blocker 1 (matches dead end): `ss_8555gswyj` (0 matches + "Unlimited" panel), `ss_120258aa5` ("queue up to date" toast over empty queue).
- Blocker 2 (companies 503): `ss_51339fwy5` (error banner + contradictory empty state).
- Blocker 3 (tenders empty): `ss_98034l3ap` (0 tenders), `ss_15784mgwa` (business-profile CTA).
