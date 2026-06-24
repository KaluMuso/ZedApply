# 12-Month Organic Traffic Forecast — ZedApply

**Baseline assumption:** Pre-expansion indexable hub count ≈ 16; post-expansion ≈ 169 hub URLs plus existing entity pages. Zambia job-search SERPs are moderate competition with strong local-intent advantage for `.com` sites with live listings.

## Methodology

Forecast uses hub-page expansion impact + entity page compounding. Numbers are **directional** for planning — validate against GSC after 90 days.

| Variable | Conservative | Base | Aggressive |
| --- | --- | --- | --- |
| Hub pages indexed (month 6) | 40% | 65% | 85% |
| Avg impressions/hub/month | 50 | 120 | 250 |
| Entity page impression growth | +5%/mo | +8%/mo | +12%/mo |
| CTR (hub pages) | 3% | 4.5% | 6% |
| Visit → registration | 2% | 3.5% | 5% |

## Monthly impressions forecast (base case)

| Month | Hub impressions | Entity impressions | Total impressions |
| --- | --- | --- | --- |
| M1 | 2,000 | 8,000 | 10,000 |
| M2 | 4,500 | 9,000 | 13,500 |
| M3 | 8,000 | 10,500 | 18,500 |
| M4 | 12,000 | 12,000 | 24,000 |
| M5 | 15,000 | 14,000 | 29,000 |
| M6 | 18,000 | 16,500 | 34,500 |
| M7 | 20,000 | 18,500 | 38,500 |
| M8 | 22,000 | 20,500 | 42,500 |
| M9 | 24,000 | 22,500 | 46,500 |
| M10 | 25,500 | 24,500 | 50,000 |
| M11 | 27,000 | 26,500 | 53,500 |
| M12 | 28,500 | 28,500 | 57,000 |

*Hub impressions ≈ 110 indexed hubs × 120 imp/hub by M6*

## Clicks & registrations (base case)

| Month | Clicks | New registrations (SEO) |
| --- | --- | --- |
| M3 | 830 | 29 |
| M6 | 1,550 | 54 |
| M12 | 2,565 | 90 |

## WhatsApp opt-ins (base case)

Assuming 60% of SEO registrations enable WhatsApp digests:

| Month | Cumulative SEO WA subscribers |
| --- | --- |
| M6 | ~200 |
| M12 | ~350 |

## Key drivers

1. **Combo pages** (`/explore/*`) capture long-tail "NGO jobs in Lusaka" queries
2. **Intelligence pages** win freshness queries ("new jobs today Zambia")
3. **Internships fix** recovers lost crawl equity from broken `/internships` URL
4. **Internal linking** accelerates hub discovery vs sitemap-only

## Risks

| Risk | Mitigation |
| --- | --- |
| Thin pages (0 jobs) | Monitor; noindex empty hubs in phase 2 |
| Slow indexing | Footer links + GSC sitemap resubmit |
| Cannibalisation | Distinct titles/H1 per combo; canonical on every hub |

## Success criteria (month 6)

- [ ] ≥15,000 organic impressions/month
- [ ] ≥50 indexed hub URLs in GSC
- [ ] ≥40 SEO-attributed registrations/month
- [ ] Top 10 ranking for ≥3 "{industry} jobs in {city}" combos
