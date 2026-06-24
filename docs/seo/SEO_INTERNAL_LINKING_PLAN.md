# Internal Linking Plan — ZedApply SEO

## Principles

1. Every hub page links to ≥3 related hubs (location, industry, intelligence)
2. Global chrome (footer) surfaces top commercial-intent queries
3. Entity pages (job detail) already link to companies and similar jobs
4. Max crawl depth from homepage to any hub: **2 clicks**

## Link graph

```mermaid
flowchart TD
  Home["/"] --> Jobs["/jobs"]
  Home --> Footer["Footer Browse jobs"]
  Footer --> LocHub["/jobs/location/{slug}"]
  Footer --> IndHub["/jobs/industry/{slug}"]
  Footer --> Intel["/opportunities/new-jobs-today"]
  Jobs --> LocHub
  LocHub --> Combo["/explore/{industry}-jobs-{location}"]
  IndHub --> Combo
  LocHub --> Intel
  Combo --> LocHub
  Combo --> IndHub
  JobDetail["/jobs/{id}"] --> Company["/companies/{slug}"]
  JobDetail --> Similar["/jobs/{id}"]
```

## Implemented surfaces

### Footer (`Footer.tsx`)

- Jobs in Lusaka, Kitwe
- NGO Jobs, Mining Jobs
- Remote Jobs
- New jobs today

### Hub page cross-links (`SeoHubLinks.tsx`)

Per hub, up to 4 sections:

| Section | Source | Limit |
| --- | --- | --- |
| Browse by location | `SEO_LOCATIONS` | 8 |
| Browse by industry | `SEO_INDUSTRIES` | 8 |
| Popular collections | `SEO_INTELLIGENCE_PAGES` | 5 |
| Work style | `SEO_EXPERIENCE_LEVELS` | 5 |
| Related searches | `SEO_COMBOS` filtered by current hub | 6 |

### Breadcrumbs (`SeoBreadcrumbs`)

`Home → Jobs → {Hub title}` (or `Home → Opportunities → {title}`)

Feeds `BreadcrumbList` JSON-LD.

## Future enhancements

- Job cards: "More jobs in {location}" link when `location` is set
- Company pages: "Jobs at {company} in Lusaka" when location data exists
- Homepage: "Popular searches" chip row linking to top 6 combos
- XML sitemap is not a substitute for HTML links — maintain both

## Anchor text guidelines

- Use descriptive anchors: "NGO jobs in Lusaka" not "click here"
- Avoid duplicate exact-match anchors on the same page
- Intelligence pages use urgency language: "New jobs today", "Closing this week"
