/** Backward-compatible re-exports; expanded taxonomy lives in ./seo/. */

import { SEO_LOCATIONS } from "./seo/locations";
import { NATIONWIDE_HUBS } from "./seo/nationwide";

export interface SeoHub {
  slug: string;
  title: string;
  description: string;
  filterValue: string;
}

export const LOCATION_HUBS: SeoHub[] = SEO_LOCATIONS.map((loc) => ({
  slug: loc.slug,
  title: loc.slug === "remote" ? "Remote Jobs Zambia" : `Jobs in ${loc.name}`,
  description: `Find jobs in ${loc.name}, Zambia — updated daily on ZedApply.`,
  filterValue: loc.filterValue,
}));

export interface CategoryHub extends SeoHub {
  filterKey: "q" | "employment_type" | "work_arrangement";
}

export const CATEGORY_HUBS: CategoryHub[] = [
  {
    slug: "ngo-jobs-zambia",
    title: "NGO Jobs Zambia",
    description: "Latest NGO and development sector vacancies across Zambia.",
    filterValue: "NGO",
    filterKey: "q",
  },
  {
    slug: "graduate-jobs-zambia",
    title: "Graduate Jobs Zambia",
    description: "Entry-level and graduate trainee roles for recent graduates.",
    filterValue: "internship",
    filterKey: "employment_type",
  },
  {
    slug: "accounting-jobs-zambia",
    title: "Accounting Jobs Zambia",
    description: "Accountant, auditor, and finance roles nationwide.",
    filterValue: "accounting",
    filterKey: "q",
  },
  {
    slug: "engineering-jobs-zambia",
    title: "Engineering Jobs Zambia",
    description: "Civil, electrical, mechanical, and mining engineering vacancies.",
    filterValue: "engineering",
    filterKey: "q",
  },
  {
    slug: "government-jobs-zambia",
    title: "Government Jobs Zambia",
    description: "Public sector and government ministry vacancies.",
    filterValue: "government",
    filterKey: "q",
  },
  {
    slug: "remote-jobs-zambia",
    title: "Remote Jobs Zambia",
    description: "Remote and hybrid-friendly jobs for Zambian professionals.",
    filterValue: "remote",
    filterKey: "work_arrangement",
  },
  {
    slug: "internship-opportunities-zambia",
    title: "Internship Opportunities Zambia",
    description: "Internships and attachments for students and recent graduates.",
    filterValue: "internship",
    filterKey: "employment_type",
  },
  {
    slug: "top-jobs-today",
    title: "Top Jobs Today in Zambia",
    description: "Latest job postings on ZedApply — updated hourly.",
    filterKey: "q",
    filterValue: "",
  },
  {
    slug: "most-applied-jobs",
    title: "Most Applied Jobs Zambia",
    description: "Roles Zambian job seekers are saving and applying to most.",
    filterKey: "q",
    filterValue: "popular",
  },
  {
    slug: "fastest-closing-jobs",
    title: "Jobs Closing Soon Zambia",
    description: "Apply before the deadline — fastest-closing opportunities.",
    filterKey: "q",
    filterValue: "closing",
  },
];

export function getLocationHub(slug: string): SeoHub | undefined {
  return LOCATION_HUBS.find((h) => h.slug === slug.toLowerCase());
}

export function getCategoryHub(slug: string): CategoryHub | undefined {
  return CATEGORY_HUBS.find((h) => h.slug === slug.toLowerCase());
}

export { NATIONWIDE_HUBS };
