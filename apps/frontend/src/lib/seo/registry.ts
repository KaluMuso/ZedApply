import { SEO_COMBOS } from "./combos";
import { SEO_EXPERIENCE_LEVELS } from "./experience-levels";
import { hubPath } from "./hub-filters";
import { SEO_INDUSTRIES } from "./industries";
import { SEO_INTELLIGENCE_PAGES } from "./intelligence";
import { SEO_LOCATIONS, getSeoLocation } from "./locations";
import { SEO_OPPORTUNITY_TYPES } from "./opportunity-types";
import type { SeoHub } from "./types";

export {
  SEO_COMBOS,
  getSeoCombo,
} from "./combos";
export {
  SEO_EXPERIENCE_LEVELS,
  getSeoExperience,
} from "./experience-levels";
export {
  SEO_INDUSTRIES,
  getSeoIndustry,
} from "./industries";
export {
  SEO_INTELLIGENCE_PAGES,
  getSeoIntelligence,
} from "./intelligence";
export { hubFiltersToJobsState, hubPath } from "./hub-filters";
export {
  SEO_LOCATIONS,
  getSeoLocation,
} from "./locations";
export {
  SEO_OPPORTUNITY_TYPES,
  getSeoOpportunity,
} from "./opportunity-types";
export type {
  SeoBreadcrumbItem,
  SeoFaqItem,
  SeoHub,
  SeoHubFilter,
  SeoJobsInitialState,
} from "./types";

/** Legacy aliases — keep sitemap and existing imports working. */
export const LOCATION_HUBS = SEO_LOCATIONS;
/** Legacy category URLs retained for index continuity and backlinks. */
const LEGACY_CATEGORY_HUBS = [
  {
    slug: "graduate-jobs-zambia",
    title: "Graduate Jobs Zambia",
    description:
      "Entry-level and graduate trainee roles for recent graduates in Zambia.",
    filterValue: "internship",
    filterKey: "employment_type" as const,
  },
  {
    slug: "remote-jobs-zambia",
    title: "Remote Jobs Zambia",
    description:
      "Remote and hybrid-friendly jobs for Zambian professionals.",
    filterValue: "remote",
    filterKey: "work_arrangement" as const,
  },
  {
    slug: "internship-opportunities-zambia",
    title: "Internship Opportunities Zambia",
    description:
      "Internships and attachments for students and recent graduates across Zambia.",
    filterValue: "internship",
    filterKey: "employment_type" as const,
  },
];

export const CATEGORY_HUBS = [
  ...SEO_INDUSTRIES.map((hub) => ({
    slug: `${hub.slug}-jobs-zambia`,
    title: hub.title,
    description: hub.description,
    filterValue: hub.filters.find((f) => f.key === "q")?.value ?? hub.slug,
    filterKey: "q" as const,
  })),
  ...LEGACY_CATEGORY_HUBS,
];

export function getLocationHub(slug: string) {
  return getSeoLocation(slug);
}

export function getCategoryHub(slug: string) {
  const normalized = slug.toLowerCase();
  const legacy = LEGACY_CATEGORY_HUBS.find((hub) => hub.slug === normalized);
  if (legacy) return legacy;

  const industry = SEO_INDUSTRIES.find(
    (hub) => `${hub.slug}-jobs-zambia` === normalized,
  );
  if (!industry) return undefined;
  return {
    slug: `${industry.slug}-jobs-zambia`,
    title: industry.title,
    description: industry.description,
    filterValue: industry.filters.find((f) => f.key === "q")?.value ?? industry.slug,
    filterKey: "q" as const,
  };
}

export const ALL_SEO_HUBS: SeoHub[] = [
  ...SEO_LOCATIONS,
  ...SEO_INDUSTRIES,
  ...SEO_OPPORTUNITY_TYPES,
  ...SEO_EXPERIENCE_LEVELS,
  ...SEO_COMBOS,
  ...SEO_INTELLIGENCE_PAGES,
];

export function getSeoHubByPath(path: string): SeoHub | undefined {
  const normalized = path.replace(/\/$/, "");
  return ALL_SEO_HUBS.find((hub) => hubPath(hub) === normalized);
}

export function countIndexableHubPages(): number {
  return (
    SEO_LOCATIONS.length +
    SEO_INDUSTRIES.length +
    SEO_OPPORTUNITY_TYPES.length +
    SEO_EXPERIENCE_LEVELS.length +
    SEO_COMBOS.length +
    SEO_INTELLIGENCE_PAGES.length +
    CATEGORY_HUBS.length
  );
}
