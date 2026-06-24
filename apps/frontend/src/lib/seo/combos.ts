/** Generate programmatic SEO hub combinations and sitemap URLs. */

import { SEO_INDUSTRIES } from "./industries";
import { SEO_LOCATIONS } from "./locations";
import { INTERNSHIP_CATEGORY_HUBS } from "./internships";
import { NATIONWIDE_HUBS } from "./nationwide";
import { SCHOLARSHIP_HUBS } from "./scholarships";
import { SITE_URL } from "@/lib/site-metadata";

export interface LocationIndustryCombo {
  locationSlug: string;
  industrySlug: string;
  path: string;
  title: string;
  description: string;
}

/** All location × industry combos (primary programmatic SEO surface). */
export function buildLocationIndustryCombos(): LocationIndustryCombo[] {
  const combos: LocationIndustryCombo[] = [];
  for (const loc of SEO_LOCATIONS) {
    for (const ind of SEO_INDUSTRIES) {
      const locLabel = loc.slug === "remote" ? "Remote" : loc.name;
      combos.push({
        locationSlug: loc.slug,
        industrySlug: ind.slug,
        path: `/jobs/${loc.slug}/${ind.slug}`,
        title: `${ind.name} Jobs in ${locLabel}`,
        description: `Find ${ind.description.toLowerCase()} in ${locLabel}, Zambia. Live listings updated daily on ZedApply.`,
      });
    }
  }
  return combos;
}

export function getLocationIndustryCombo(
  locationSlug: string,
  industrySlug: string,
): LocationIndustryCombo | undefined {
  return buildLocationIndustryCombos().find(
    (c) => c.locationSlug === locationSlug && c.industrySlug === industrySlug,
  );
}

export interface SitemapHubEntry {
  url: string;
  priority: number;
  changefreq: "daily" | "weekly" | "monthly";
}

/** All indexable programmatic hub URLs for sitemap generation. */
export function buildHubSitemapEntries(): SitemapHubEntry[] {
  const entries: SitemapHubEntry[] = [];

  for (const combo of buildLocationIndustryCombos()) {
    entries.push({
      url: `${SITE_URL}${combo.path}`,
      priority: 0.7,
      changefreq: "daily",
    });
  }

  for (const loc of SEO_LOCATIONS) {
    entries.push({
      url: `${SITE_URL}/jobs/location/${loc.slug}`,
      priority: 0.75,
      changefreq: "daily",
    });
  }

  for (const hub of NATIONWIDE_HUBS) {
    entries.push({
      url: `${SITE_URL}/jobs/zambia/${hub.slug}`,
      priority: 0.75,
      changefreq: "daily",
    });
  }

  for (const cat of INTERNSHIP_CATEGORY_HUBS) {
    entries.push({
      url: `${SITE_URL}/internships/${cat.slug}`,
      priority: 0.7,
      changefreq: "daily",
    });
  }

  for (const hub of SCHOLARSHIP_HUBS) {
    entries.push({
      url: `${SITE_URL}/scholarships/${hub.slug}`,
      priority: 0.65,
      changefreq: "weekly",
    });
  }

  entries.push(
    { url: `${SITE_URL}/internships`, priority: 0.8, changefreq: "daily" },
    { url: `${SITE_URL}/scholarships`, priority: 0.75, changefreq: "weekly" },
  );

  return entries;
}

export function countIndexableHubPages(): number {
  return buildHubSitemapEntries().length;
}
