# Conversion Funnel Report — SEO Landing Pages

## Funnel stages

```mermaid
flowchart LR
  Organic["Organic search click"] --> Hub["SEO hub page"]
  Hub --> Primary["WhatsApp CTA"]
  Hub --> Secondary["Create free account"]
  Hub --> Tertiary["Weekly digest /pricing"]
  Primary --> Auth["/auth OTP"]
  Auth --> Profile["CV upload /profile"]
  Profile --> Matches["/matches"]
  Matches --> Apply["Job application"]
  Matches --> WA["WhatsApp digest opt-in"]
```

## CTAs per SEO page (`SeoLeadCapture`)

| Priority | Label | Destination | Captures |
| --- | --- | --- | --- |
| Primary | Receive matching jobs via WhatsApp | `/auth?next=/profile` | Phone, optional email |
| Secondary | Create free account | Same | Account creation |
| Tertiary | Subscribe to weekly digest | `/pricing` | Paid tier consideration |

### Form fields

- Phone (+260 format)
- Email (optional)
- Preferred industry (select)
- Preferred location (select)

Pre-filled query params passed to `/auth` when provided.

## Conversion metrics to track (Plausible + backend)

| Event | Definition |
| --- | --- |
| `seo_hub_view` | Pageview on `/jobs/location/*`, `/explore/*`, etc. |
| `seo_cta_click` | Click primary CTA (add custom event — future) |
| `auth_complete` | OTP verified from `next=/profile` referrer |
| `cv_upload` | First CV upload within 7d of auth |
| `whatsapp_opt_in` | Notification preferences enabled |

## Optimisation notes

- Hub pages show **live job listings** above the fold (JobsPageClient) — reduces bounce
- FAQ section addresses "Is it free?" and "How often updated?" — common SERP objections
- WhatsApp-first CTA aligns with Zambian user behaviour (per product positioning)
- Pricing CTA targets users ready for weekly digest (Starter tier K125)

## A/B tests (future)

1. CTA order: WhatsApp-first vs "Browse jobs free"
2. Lead form above vs below listings
3. Social proof strip ("X jobs added this week")
