import type { SeoOpportunityHub } from "./types";

/** Opportunity-type landing pages (jobs, internships, scholarships, etc.). */
export const SEO_OPPORTUNITY_TYPES: SeoOpportunityHub[] = [
  {
    kind: "opportunity",
    slug: "jobs",
    title: "Jobs in Zambia",
    keyword: "jobs in Zambia",
    description:
      "Browse the latest job vacancies across Zambia — updated daily from employers, NGOs, and recruiters.",
    filters: [],
  },
  {
    kind: "opportunity",
    slug: "graduate-jobs",
    title: "Graduate Jobs Zambia",
    keyword: "graduate jobs Zambia",
    description:
      "Entry-level and graduate trainee roles for recent graduates in Zambia.",
    filters: [{ key: "q", value: "graduate" }],
  },
  {
    kind: "opportunity",
    slug: "apprenticeships",
    title: "Apprenticeships in Zambia",
    keyword: "apprenticeships Zambia",
    description:
      "Apprenticeship and trainee programmes for school leavers and young professionals.",
    filters: [{ key: "q", value: "apprenticeship" }],
  },
  {
    kind: "opportunity",
    slug: "scholarships",
    title: "Scholarships in Zambia",
    keyword: "scholarships Zambia",
    description:
      "Scholarship and bursary opportunities for Zambian students and graduates.",
    filters: [{ key: "q", value: "scholarship" }],
  },
  {
    kind: "opportunity",
    slug: "internships",
    title: "Internships in Zambia",
    keyword: "internships Zambia",
    description:
      "Internships and attachments for students and recent graduates across Zambia.",
    filters: [{ key: "employment_type", value: "internship" }],
  },
  {
    kind: "opportunity",
    slug: "fellowships",
    title: "Fellowships in Zambia",
    keyword: "fellowships Zambia",
    description:
      "Fellowship and research placements for professionals and graduates.",
    filters: [{ key: "q", value: "fellowship" }],
  },
  {
    kind: "opportunity",
    slug: "grants",
    title: "Grants in Zambia",
    keyword: "grants Zambia",
    description:
      "Grant funding opportunities for NGOs, researchers, and community projects.",
    filters: [{ key: "q", value: "grant" }],
  },
  {
    kind: "opportunity",
    slug: "tenders",
    title: "Tenders in Zambia",
    keyword: "tenders Zambia",
    description:
      "Government and NGO procurement tenders — browse open opportunities on ZedApply.",
    filters: [{ key: "q", value: "tender" }],
  },
  {
    kind: "opportunity",
    slug: "volunteer",
    title: "Volunteer Opportunities Zambia",
    keyword: "volunteer opportunities Zambia",
    description:
      "Volunteer roles with NGOs and community organisations across Zambia.",
    filters: [{ key: "q", value: "volunteer" }],
  },
];

export function getSeoOpportunity(slug: string): SeoOpportunityHub | undefined {
  return SEO_OPPORTUNITY_TYPES.find((hub) => hub.slug === slug.toLowerCase());
}
