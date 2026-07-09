# Sponsored Notifications — Design Plan

Status: **plan only** (no code yet). Extends the admin broadcast/notification
system so a paying advertiser (another company) can send a targeted, clearly
labelled sponsored push/WhatsApp notification to a segment of ZedApply users —
targetable by **location and skills** (plus the existing tier/activity/frequency
segments already shipped).

## Why keep it separate from normal broadcasts
A sponsored notification differs from a first-party one in three ways: it must
be **disclosed** ("Sponsored"), it links to an **external** advertiser URL (not
an internal `/deep-link`), and its **clicks must be counted** for billing and
reporting. So it gets its own fields + a distinct preview treatment rather than
overloading the plain broadcast.

## Data model (new migration, when built)

### `advertisers` (new table)
| column | type | notes |
|---|---|---|
| id | uuid pk | |
| name | text | shown as "Sponsored · {name}" |
| logo_url | text | advertiser logo (their brand, not ZedApply's) |
| contact_email | text | billing / account contact |
| is_active | bool | gate |
| created_at | timestamptz | |

### `admin_notification_campaigns` (extend existing)
| column | type | notes |
|---|---|---|
| is_sponsored | bool default false | flips the sponsored treatment |
| advertiser_id | uuid null → advertisers.id | who is paying |
| click_url | text null | **external** advertiser landing URL (distinct from `url`, the internal deep link) |
| target_skills | text[] null | skills segment (any-match) |
| clicks | int default 0 | click counter for billing |
| price_ngwee | int null | agreed campaign price |

`url` (internal deep link) stays for the app-side attribution; `click_url` is
where the ad actually sends the user. Keeping both means you can still route
through an internal redirector for tracking, then 302 to `click_url`.

## Targeting (location + skills)
Reuse the segment machinery already shipped (`_apply_audience_filter`):
- **location** — `users.location ILIKE %value%` (already live).
- **skills** — add a `target_skills` filter: users whose CV skills intersect the
  advertiser's chosen skills. Query `cv_skills`/`user_skills` (whichever the CV
  pipeline populates) `IN (target_skills)` → distinct user_ids, intersect with
  the location set. This is the one new query to add for sponsored targeting.
- Combine with the existing tier/activity/frequency filters (AND semantics).

## Delivery & disclosure
- **Push**: title stays the ad copy; body prefixed or badged "Sponsored · {name}";
  `icon` = advertiser `logo_url` (falls back to ZedApply icon); `data.url` routes
  through the click-tracking redirector → `click_url`.
- **WhatsApp** (optional, higher bar): same, but WhatsApp policy is stricter on
  promotional content — start push-only, add WhatsApp later behind a flag.
- Always render a visible **"Sponsored · {advertiser}"** line (ad-disclosure best
  practice + trust).

## Click tracking & billing
- Route the notification's action through `GET /r/ad/{campaign_id}` which
  `UPDATE … SET clicks = clicks + 1` then 302 to `click_url`.
- Report per-campaign: recipients_sent, clicks, CTR, price → simple invoice line.
- Billing model options (pick later): flat fee per send, CPM (per 1,000
  delivered), or CPC (per click). CPC is easiest to justify to advertisers and
  falls straight out of the `clicks` counter.

## Admin UI (compose form additions)
- A "Sponsored ad" toggle → reveals: advertiser picker (from `advertisers`),
  advertiser logo preview, and the **external `click_url`** field.
- Skills multi-select + location input feed the targeting.
- Preview switches to the sponsored treatment: advertiser logo, "Sponsored ·
  {name}" label, ad copy, and the external URL chip.
- Campaign history shows advertiser + clicks + CTR for sponsored rows.

## Suggested build order
1. `advertisers` table + minimal admin CRUD.
2. Campaign sponsored fields (migration) + schema + skills-targeting query.
3. Click-tracking redirector endpoint + counter.
4. Compose-form sponsored section + sponsored preview.
5. WhatsApp sponsored delivery (flag-gated) + reporting/invoice view.

## Open product decisions (need your call before build)
- Billing model (flat / CPM / CPC).
- Do advertisers self-serve, or does an admin compose on their behalf? (Recommend
  admin-composed first — no advertiser auth needed for v1.)
- WhatsApp sponsored sends yes/no (policy + spam risk).
- Frequency caps per user (avoid ad fatigue).
