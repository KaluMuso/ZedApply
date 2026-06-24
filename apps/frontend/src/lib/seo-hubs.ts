/** SEO hub definitions for programmatic location and category landing pages. */

export interface SeoHub {
  slug: string;
  title: string;
  description: string;
  /** Jobs API filter value (location column / search term). */
  filterValue: string;
}

export const LOCATION_HUBS: SeoHub[] = [
  {
    slug: "lusaka",
    title: "Jobs in Lusaka",
    description:
      "Find jobs in Lusaka, Zambia — accounting, engineering, NGO, government, and graduate roles updated daily on ZedApply.",
    filterValue: "Lusaka",
  },
  {
    slug: "kitwe",
    title: "Jobs in Kitwe",
    description:
      "Browse Kitwe job openings on the Copperbelt — mining, logistics, retail, and professional roles on ZedApply.",
    filterValue: "Kitwe",
  },
  {
    slug: "ndola",
    title: "Jobs in Ndola",
    description:
      "Discover Ndola vacancies — corporate, industrial, and public-sector opportunities across Zambia.",
    filterValue: "Ndola",
  },
  {
    slug: "livingstone",
    title: "Jobs in Livingstone",
    description:
      "Tourism, hospitality, and professional jobs in Livingstone — apply with AI-matched CV insights on ZedApply.",
    filterValue: "Livingstone",
  },
  {
    slug: "kabwe",
    title: "Jobs in Kabwe",
    description:
      "Kabwe job listings — local employers and national recruiters hiring in Central Province.",
    filterValue: "Kabwe",
  },
  {
    slug: "chipata",
    title: "Jobs in Chipata",
    description:
      "Eastern Province roles in Chipata — NGO, agriculture, and graduate opportunities on ZedApply.",
    filterValue: "Chipata",
  },
  {
    slug: "solwezi",
    title: "Jobs in Solwezi",
    description:
      "North-Western Province jobs in Solwezi — mining support, trades, and office roles.",
    filterValue: "Solwezi",
  },
  {
    slug: "mansa",
    title: "Jobs in Mansa",
    description:
      "Luapula Province vacancies in Mansa — public sector, NGO, and private employers.",
    filterValue: "Mansa",
  },
  {
    slug: "remote",
    title: "Remote Jobs Zambia",
    description:
      "Work-from-home and remote-friendly roles for Zambian professionals — filter remote jobs on ZedApply.",
    filterValue: "Remote",
  },
];

export interface CategoryHub extends SeoHub {
  /** Query param key for JobsPageClient filters. */
  filterKey: "q" | "employment_type" | "work_arrangement";
}

export const CATEGORY_HUBS: CategoryHub[] = [
  {
    slug: "ngo-jobs-zambia",
    title: "NGO Jobs Zambia",
    description:
      "Latest NGO and development sector vacancies across Zambia — matched to your CV on ZedApply.",
    filterValue: "NGO",
    filterKey: "q",
  },
  {
    slug: "graduate-jobs-zambia",
    title: "Graduate Jobs Zambia",
    description:
      "Entry-level and graduate trainee roles for recent graduates in Zambia.",
    filterValue: "internship",
    filterKey: "employment_type",
  },
  {
    slug: "accounting-jobs-zambia",
    title: "Accounting Jobs Zambia",
    description:
      "Accountant, auditor, and finance roles — Lusaka, Copperbelt, and nationwide.",
    filterValue: "accounting",
    filterKey: "q",
  },
  {
    slug: "engineering-jobs-zambia",
    title: "Engineering Jobs Zambia",
    description:
      "Civil, electrical, mechanical, and mining engineering vacancies in Zambia.",
    filterValue: "engineering",
    filterKey: "q",
  },
  {
    slug: "government-jobs-zambia",
    title: "Government Jobs Zambia",
    description:
      "Public sector and government ministry vacancies — civil service and parastatal roles.",
    filterValue: "government",
    filterKey: "q",
  },
  {
    slug: "remote-jobs-zambia",
    title: "Remote Jobs Zambia",
    description:
      "Remote and hybrid-friendly jobs for Zambian professionals.",
    filterValue: "remote",
    filterKey: "work_arrangement",
  },
  {
    slug: "internship-opportunities-zambia",
    title: "Internship Opportunities Zambia",
    description:
      "Internships and attachments for students and recent graduates across Zambia.",
    filterValue: "internship",
    filterKey: "employment_type",
  },
  {
    slug: "top-jobs-today",
    title: "Top Jobs Today in Zambia",
    description: "Latest job postings on ZedApply — updated hourly from live listings.",
    filterKey: "q",
    filterValue: "",
  },
  {
    slug: "most-applied-jobs",
    title: "Most Applied Jobs Zambia",
    description: "Roles Zambian job seekers are saving and applying to most this week.",
    filterKey: "q",
    filterValue: "popular",
  },
  {
    slug: "fastest-closing-jobs",
    title: "Jobs Closing Soon Zambia",
    description: "Apply before the deadline — fastest-closing opportunities on ZedApply.",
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
