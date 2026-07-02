# Social + WhatsApp Automation Plan — 2026-07-02

Audit of ZedApply's owned social accounts (via browser, logged-out public views) and a low-effort automation plan to keep them fresh without daily hand-posting.

**Business context**: ~29 registered users, 2 paid (per brief; `STATUS_REPORT_2026_07_02.md` is not present in the repo). Every recommendation below is judged on one metric: **does it convert an observer into a zedapply.com signup**, not follower counts.

**The headline insight from this audit**: ZedApply already has a working content *engine* — an AI content factory generating 6 post formats daily into `public.content_posts`, a WhatsApp-channel publisher wired through the notification queue, behavioral-content aggregations, and n8n schedules driving all of it. What's missing is not generation or scheduling; it's **distribution to the four public networks**, which are currently empty shells. This plan is mostly "connect existing pipes", not "build a system".

---

## 1. Current-state audit

Audited 2026-07-02 from logged-out browser views. Numbers are what a prospective user sees.

| Channel | Followers | Posts (last 30d) | Most-engaged post | Bio / link | Empty-state problems |
|---|---|---|---|---|---|
| **Facebook** ([ZedApplyZM](https://web.facebook.com/ZedApplyZM)) | **52** | ≥1 visible (logged-out view caps the feed; photos suggest ~3–5 branded posts total) | "What's hiring in Zambia right now? (June 2026)" — **1 like, 0 comments** (posted 2d ago) | ✅ Good bio ("Zambia's first AI-powered job platform… Built in Lusaka by Vergeo Group") + zedapply.com link | 0 reviews ("Not yet rated"); no visible pinned post; engagement near zero |
| **YouTube** ([ZedApply Zambia](https://www.youtube.com/channel/UC1ezG4V_ZfO6ZaXzHc4QTLg)) | not displayed (effectively 0) | **0 — "This channel doesn't have any content"** | n/a | One-line description with typo: "Best **Ai** Matching Job and Tender Platform in Zambia"; no link block, no banner | Channel is 100% empty: no videos, no shorts, no banner, no trailer |
| **TikTok** ([@zedapplyzm](https://www.tiktok.com/@zedapplyzm)) | **0** (0 following, 0 likes) | **0 — "No content"** | n/a | Bio: "Zambia's Smartest **Ai** Job Matching Platform"; **no link** | Zero videos; profile is a placeholder |
| **Instagram** ([@zedapplyzm](https://www.instagram.com/zedapplyzm/)) | **0** | 1 post total (lifetime) | n/a (1 post, 0 engagement visible) | **Display name is "Convergeo Zambia", not ZedApply**; bio empty; no link | Wrong brand name, empty bio, no link-in-bio, no highlights |
| **Meta Business Manager** (asset 821893287682259) | — | — | — | — | Login-gated; not audited (session not authenticated; brief prohibits scraping private Meta business data) |
| **WhatsApp Channel** | — | — | — | — | URL not provided during session; not audited. Automation feasibility covered in §4 (already implemented in backend) |

**Blunt summary**: Facebook is the only channel with a pulse (52 followers, correct branding, recent post). YouTube and TikTok are empty placeholders. Instagram is actively harmful in its current state — a prospective user who checks it sees a wrong-named, empty account and concludes the product is dead. Fixing bios/branding is §7 (hand work, this week); automation is worthless until the shells look alive.

Cross-reference: `UX_WALKTHROUGH_2026_07_02.md` — the matching pipeline currently produces 0 matches for a CV-complete account. "Success snippet" content (§2c) depends on that P0 being fixed; don't wait on it to start formats (a) and (b).

---

## 2. Content pattern that works for a Zambian jobs product

Lean cadence: **1 post/day/channel, drawn from a 3-format rotation** — all three formats already have backend support.

### a) Fresh job of the day (fully automatable today)
- Source: top-scored recent row from `public.jobs` (quality score + recency + salary presence as tiebreakers).
- `channel_publisher.format_new_job_channel_post()` already formats exactly this (title, company, location, salary in Kwacha, closing date, deep link).
- CTA is the deep link `zedapply.com/jobs/{id}` — this is the highest-conversion format because the reader's next click *is* the product.
- Facebook/WhatsApp: text + link. Instagram: needs a card image — render the existing job data onto a branded PNG template (one-time template; Pillow/HTML-to-image in the backend, or a Canva template filled by n8n).

### b) Career / CV tip (fully automatable today)
- `content_factory.py` already generates `cv_tip`, `interview_tip`, `career_advice`, `market_insight`, `carousel`, `reel_script` daily via OpenRouter into `public.content_posts` — with ZedApply CTAs baked into the prompts.
- Today these only reach the WhatsApp channel (`content_repost_channel`). Extending distribution to FB/IG is a publisher change, not a content change.

### c) Success snippet (manual review required — keep it that way)
- Anonymized match stories ("A procurement officer in Kitwe matched 87% with a role that closed in 3 days — she applied the same morning").
- **Gate**: requires real matches flowing (currently blocked by the matching P0) and consent/anonymization review. Queue these as `content_posts` rows with `metadata.requires_review = true`; a human flips them to approved. Never auto-publish this format.
- Until real stories exist, substitute "platform stat" posts from the behavioral engine (`behavioral_content.py` already aggregates most-saved jobs, weekly signups) — "400+ live vacancies on ZedApply right now" is the same social proof without privacy risk.

**Weekly rhythm** (per channel, ~5 min/week of human attention):
- Mon: job of the day · Tue: CV tip · Wed: job of the day · Thu: market insight/stat · Fri: job of the day ("closing soon" variant — deadline urgency converts) · Sat: career advice · Sun: rest or success snippet when available.
- TikTok/YouTube Shorts are **not** in the daily loop (video production ≠ automatable at current team size). The content factory already emits `reel_script`/`tiktok_script` rows — batch-record 4–6 of them in one sitting per month (see §7).

---

## 3. Automation architecture proposal

**Principle: reuse the existing spine.** The pipeline `content generator → Postgres queue → publisher service → n8n cron` already exists and logs to `automation_metrics` + `channel_publish_log`. Extend it; do not buy a parallel system.

### Content queue: `public.content_posts` (existing — no new table)
- Already has `kind`, `platform`, `title`, `body`, `metadata` (JSONB), and the publisher already stamps `metadata.channel_published_at` for idempotency.
- Additions via one new migration (do **not** edit migration 149): extend the `platform` CHECK to include `'instagram'`; add optional `scheduled_for TIMESTAMPTZ` and `status TEXT DEFAULT 'draft' CHECK (status IN ('draft','approved','published','failed'))` for the review gate on format (c). Everything else fits in `metadata`.
- Airtable/Sheets rejected: adds an external auth surface, another failure mode, and $0 of benefit over a table the publisher already reads.

### Scheduler: n8n (existing)
- New workflow `social_queue_select_nightly.json`: **cron 20:00 CAT (18:00 UTC)** → `POST /api/v1/growth-automation/social-queue-tick` → backend picks tomorrow's post per channel (rotation logic above), marks `scheduled_for`, sends the operator a WAHA preview message (reuse the "Notify Operator (WAHA)" node pattern from `behavioral_social_hooks_daily.json`). Silence = consent; publishing proceeds next morning unless the operator replies to skip.
- Existing publish crons stay as-is (content factory 08:00 UTC, channel auto-publish every 5 min).

### Posting: official Meta Graph API for FB + IG; defer TikTok/YouTube
| Channel | Mechanism | Why |
|---|---|---|
| Facebook Page | Graph API `POST /{page-id}/feed` (text+link) or `/photos` | Free, reliable, 2 new env vars. `channel_publisher.py` already has an optional `facebook_group_webhook_url` hook — replace/augment with a direct Graph call in the same service. |
| Instagram | Graph API content publishing (`/{ig-user-id}/media` → `/media_publish`) | Free. Requires IG **Professional** account linked to the FB Page (manual prereq, §7). Images required — job-card PNG template. |
| WhatsApp Channel | Already implemented (`whatsapp_channel.py` via WAHA) | §4. |
| TikTok | **Defer.** Content Posting API requires app review/audit; unofficial APIs risk the account | Post batch-recorded videos by hand, 1–2×/week, from the generated scripts. |
| YouTube Shorts | **Defer** automation. Data API upload = 1,600 quota units (10k/day free — fine), but the bottleneck is producing video, not uploading | Same batch-recording approach. Revisit if Shorts get traction. |
| Buffer/Publer | **Not recommended now** | Buffer free = 3 channels/10 queued posts (workable but another auth surface + manual queue top-ups); Publer ≈ $12/mo vs $30/mo total budget. n8n + Graph API achieves the same for $0. |

### Env vars needed
```
# existing (verify set in prod)
WHATSAPP_PUBLISH_CHANNEL_ID=        # channel id, @newsletter suffix auto-added
WHATSAPP_CHANNEL_PUBLISH_ENABLED=true
OPENROUTER_API_KEY=                 # content factory
ADMIN_API_KEY=                      # n8n -> backend auth
WAHA_API_URL= / WAHA_API_KEY=

# new
META_PAGE_ID=                       # ZedApplyZM page id
META_PAGE_ACCESS_TOKEN=             # long-lived page token (60d; refresh flow or System User token via Business Manager = non-expiring)
IG_BUSINESS_ACCOUNT_ID=             # after IG professional conversion + page link
SOCIAL_PUBLISH_ENABLED=false        # master kill-switch, default off
```

### Cost estimate
| Item | Cost |
|---|---|
| Meta Graph API (FB + IG publishing) | **K0** (free) |
| n8n, WAHA | Already running (existing docker) |
| OpenRouter content generation | Already budgeted (`content_factory_daily_limit=10`; ~6 small completions/day ≈ cents/month) |
| Job-card image rendering (Pillow in backend) | K0 |
| **Total new spend** | **$0/mo** — fits the $30/mo cap untouched |

### Per-channel API quotas (vs our ~1–2 posts/day need)
- **FB Page feed**: standard Graph rate limits (~200 calls/user/hr) — thousands of times our volume.
- **IG content publishing**: hard cap **50 API-published posts / 24h** per IG account — we need 1–2.
- **WhatsApp channel via WAHA**: self-hosted, no vendor quota; existing notification queue already throttles.
- **YouTube Data API** (if ever): 10,000 units/day free; 1 upload = 1,600 units → 6 uploads/day ceiling.
- **TikTok**: requires approved app + audit before any API posting (why it's deferred).

---

## 4. WhatsApp channel automation

**Feasibility: solved — this codebase already publishes to WhatsApp Channels through WAHA.** `app/services/whatsapp_channel.py` normalizes the channel id to `{id}@newsletter` and sends through the central notification queue (`message_type="channel_publish"`), and `whatsapp_channel_auto_publish.json` already drives it every 5 minutes post-ingest. One caveat to verify at deploy time: newsletter/channel send support depends on WAHA build/version — text posts work on current WAHA; media-to-channel may require WAHA Plus. Test one media post before scheduling any.

What to add on top (both are thin wrappers over existing services):
1. **Weekly digest of top matches** — reuse the weekly digest logic behind `weekly_digest_dual_channel.json`, but aggregate platform-wide instead of per-user: "This week on ZedApply: 47 new roles, top sectors X/Y/Z, 3 closing Monday → zedapply.com/jobs". New endpoint `POST /growth-automation/channel-weekly-digest`, scheduled Sunday 18:00 CAT next to the existing Sunday growth loop.
2. **Job-of-the-day teaser** — already effectively exists (`channel_publish_job/{job_id}` + auto-publish workflow). Change: make the daily slot deliberately pick the **top-scored** job (§2a selection) rather than newest-ingested, and format with the closing-date urgency line.

No manual-button fallback needed in admin — the pipe is automated end-to-end already. The admin escape hatch that *is* worth adding: a "skip today's post" reply handled by the operator-notify step (§3 scheduler).

---

## 5. Existing n8n workflow inventory to extend

`infra/n8n/` contains 30 workflows. Directly relevant:

| Workflow | Does today | Reuse |
|---|---|---|
| `content_factory_v1.json` | Daily 08:00 UTC → generates 6 content pieces → reposts to WhatsApp channel | **Extend**: after repost step, add FB/IG publish call (or point it at a new backend endpoint that fans out) |
| `whatsapp_channel_auto_publish.json` | Every 5 min → deadline reminders + daily behavioral publish slot | **Keep as-is**; adjust daily-slot job selection to top-scored |
| `behavioral_content_engine_v2.json` | Daily 10:00 UTC → publishes DB-aggregated social proof | **Reuse** as the "platform stat" fallback for format (c) |
| `behavioral_social_hooks_daily.json` | Daily 11:00 CAT → fetches growth insights, formats hooks, **WAHA-notifies the operator** | **Reuse the operator-notify pattern** for the §3 preview/approval step |
| `growth_insights_content_daily.json` | Daily 09:00 → formats social posts from growth insights (currently dead-ends — no publish step) | **Extend**: wire its output into `content_posts` so it feeds the queue instead of evaporating |
| `weekly_digest_dual_channel.json` / `daily_digest_dual_channel.json` | Per-user email+WhatsApp digests | **Reuse aggregation logic** for §4 weekly channel digest |
| `weekly_whatsapp_growth_loop.json` | Sunday growth + referral broadcast | Schedule §4 weekly digest alongside it |
| `heartbeat_workflow.json`, `error_handler.json` | Infra plumbing | Register new workflows with the same error handler |

**Genuinely new workflows needed: one** — `social_queue_select_nightly.json` (20:00 CAT queue-tick + operator preview). Everything else is node additions to existing workflows plus backend endpoint work.

New backend work: Graph API publisher in `channel_publisher.py` (FB text/link + IG image publish), job-card PNG renderer, `social-queue-tick` endpoint, one migration extending `content_posts`. That's the entire build.

---

## 6. Prioritized backlog

| # | Item | Effort | Expected lift | Depends on |
|---|---|---|---|---|
| **P0-1** | Hand-fix all profiles (§7): IG rename/bio/link, TikTok link, YT description+banner, FB pin | 0 eng (1–2h founder) | Removes "dead product" signal for every profile visitor; prerequisite for everything below | — |
| **P0-2** | FB Page auto-posting via Graph API: extend `channel_publisher.publish_text_to_channels` with `POST /{page-id}/feed`; add env vars + kill-switch; wire into `content_factory_v1` repost step | ~1 day | FB goes from ~1 post/week to 7/week with deep links; the only channel with existing followers gets daily signup paths. KPI: FB referral sessions (add `?utm_source=fb` to links), target 20+/wk | Page token from Business Manager |
| **P0-3** | Point the daily WhatsApp channel slot at top-scored job + closing-date urgency copy | ~0.5 day | Higher CTR per post on the already-automated channel. KPI: channel post → job-page clicks | — |
| **P1-1** | `social_queue_select_nightly` workflow (20:00 CAT tick, rotation, WAHA operator preview, skip-reply) | 1–2 days | Converts "automation" into "trusted automation" — founder sees tomorrow's post; prevents embarrassing outputs with zero daily effort | P0-2 |
| **P1-2** | Job-card PNG renderer (Pillow template: title/company/salary/deadline/QR) + IG publishing via Graph content API | 2–3 days | Unlocks Instagram + reusable card images for FB/WhatsApp (image posts outperform text on Meta). KPI: IG account alive, ≥5 posts/wk | IG professional conversion + page link (§7); P0-2 token |
| **P1-3** | Weekly platform digest to WhatsApp channel (§4.1) | 1 day | Weekly re-engagement touch for channel subscribers. KPI: Monday job-page traffic bump | — |
| **P2-1** | Wire `growth_insights_content_daily` output into `content_posts` (stop generating into the void) | 0.5 day | More format variety in the queue for free | P1-1 |
| **P2-2** | Success-snippet pipeline with `requires_review` gate + admin approve | 1–2 days | Highest-trust content format; social proof that converts | Matching P0 fixed (see UX walkthrough); real users matching |
| **P2-3** | Batch-record 4–6 TikTok/Shorts from generated `reel_script` rows; hand-post; measure before automating | 0 eng (founder ½ day/mo) | Tests whether short video moves signups at all before any API investment | P0-1 |
| **P2-4** | UTM discipline + weekly `channel_publish_log` → signups report (extend `automation_metrics`) | 1 day | Makes every later decision evidence-based; kills formats that don't convert | P0-2 |

Deliberately **not** proposed: paid ads (at 29 users / 2 paid there is no LTV number to compute payback against — revisit after organic funnel shows conversion); Buffer/Publer subscriptions (see §3); TikTok/YouTube API automation (audit friction + no video pipeline).

---

## 7. Non-code recommendations (do by hand this week)

1. **Instagram (worst offender, 15 min)**: rename "Convergeo Zambia" → "ZedApply", handle stays @zedapplyzm; write the bio (reuse Facebook's); add link `zedapply.com?utm_source=ig`; convert to a **Professional (Business) account** and link it to the ZedApplyZM Facebook Page — this is also the technical prerequisite for P1-2 API posting.
2. **TikTok (10 min)**: fix bio typo "Ai" → "AI"; add website link (business accounts can add links); post 1 placeholder video (even a 15s screen recording of the matching flow) so the profile isn't "No content".
3. **YouTube (20 min)**: fix "Ai" typo; write a 2–3 sentence description with zedapply.com link; upload banner (reuse FB cover art); add channel links block.
4. **Facebook (15 min)**: pin the strongest existing post ("What's hiring in Zambia right now?"); seed reviews — ask the 2 paying users + friendly early users for a page review ("Not yet rated" on a hiring platform undermines trust); check the page CTA button points at zedapply.com/auth.
5. **Business Manager (15 min)**: while in there for the page token (P0-2), confirm the IG account is added as an asset and generate a **System User** long-lived token so the automation never dies to token expiry.
6. **WhatsApp channel**: share the channel URL (it was not available during this audit) and add it to the website footer + post-signup screen — the channel is the one place ZedApply already automates daily content, so aim existing traffic at it.
7. **Cross-link everything**: put the 4 social URLs in the site footer; today the accounts are orphaned from the product.

---

*Audit method: logged-out public browser views on 2026-07-02 (Chrome MCP). Facebook's logged-out view truncates the post feed, so FB post-frequency is a lower bound. Business Manager and the WhatsApp channel were not audited (auth wall / URL not provided). No posts were made from this session.*
