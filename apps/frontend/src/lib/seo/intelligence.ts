import type { SeoIntelligenceHub } from "./types";

/** Live-data intelligence pages that refresh from the jobs API. */
export const SEO_INTELLIGENCE_PAGES: SeoIntelligenceHub[] = [
  {
    kind: "intelligence",
    slug: "new-jobs-today",
    title: "New Jobs Today in Zambia",
    keyword: "new jobs today Zambia",
    description:
      "The newest job postings added to ZedApply today — apply before listings close.",
    filters: [{ key: "sort", value: "recent" }],
  },
  {
    kind: "intelligence",
    slug: "closing-this-week",
    title: "Jobs Closing This Week in Zambia",
    keyword: "jobs closing this week Zambia",
    description:
      "Vacancies with deadlines approaching this week — don't miss your chance to apply.",
    filters: [{ key: "list_preset", value: "closing" }],
  },
  {
    kind: "intelligence",
    slug: "highest-paying-jobs",
    title: "Highest Paying Jobs in Zambia",
    keyword: "highest paying jobs Zambia",
    description:
      "Roles with published salary ranges — compare compensation across Zambia.",
    filters: [{ key: "list_preset", value: "with_salary" }],
  },
  {
    kind: "intelligence",
    slug: "latest-internships",
    title: "Latest Internships in Zambia",
    keyword: "latest internships Zambia",
    description:
      "The most recent internship and attachment postings for students and graduates.",
    filters: [
      { key: "employment_type", value: "internship" },
      { key: "sort", value: "recent" },
    ],
  },
  {
    kind: "intelligence",
    slug: "latest-scholarships",
    title: "Latest Scholarships in Zambia",
    keyword: "latest scholarships Zambia",
    description:
      "Recently posted scholarship and bursary opportunities for Zambian students.",
    filters: [
      { key: "q", value: "scholarship" },
      { key: "sort", value: "recent" },
    ],
  },
  {
    kind: "intelligence",
    slug: "latest-apprenticeships",
    title: "Latest Apprenticeships in Zambia",
    keyword: "latest apprenticeships Zambia",
    description:
      "New apprenticeship and trainee programmes posted on ZedApply.",
    filters: [
      { key: "q", value: "apprenticeship" },
      { key: "sort", value: "recent" },
    ],
  },
  {
    kind: "intelligence",
    slug: "most-competitive-roles",
    title: "Most Competitive Roles in Zambia",
    keyword: "competitive jobs Zambia",
    description:
      "High-demand roles in banking, ICT, engineering, and NGO sectors — move fast.",
    filters: [{ key: "q", value: "manager" }],
  },
];

export function getSeoIntelligence(slug: string): SeoIntelligenceHub | undefined {
  return SEO_INTELLIGENCE_PAGES.find((hub) => hub.slug === slug.toLowerCase());
}
