/** SEO category landing pages — high-intent job search keywords for Zambia. */
export const SEO_CATEGORIES = [
  {
    slug: "ngo-jobs-zambia",
    title: "NGO Jobs Zambia",
    description:
      "Find NGO and nonprofit jobs across Zambia. Browse openings at international NGOs, local charities, and development organisations.",
    search: "ngo",
    employmentType: "" as const,
  },
  {
    slug: "graduate-jobs-zambia",
    title: "Graduate Jobs Zambia",
    description:
      "Entry-level and graduate trainee positions for recent university graduates in Zambia.",
    search: "graduate",
    employmentType: "" as const,
  },
  {
    slug: "accounting-jobs-zambia",
    title: "Accounting Jobs Zambia",
    description:
      "Accountant, finance, and audit roles across Lusaka, Kitwe, Ndola, and nationwide.",
    search: "accountant",
    employmentType: "" as const,
  },
  {
    slug: "engineering-jobs-zambia",
    title: "Engineering Jobs Zambia",
    description:
      "Engineering and technical jobs in mining, construction, energy, and manufacturing.",
    search: "engineer",
    employmentType: "" as const,
  },
  {
    slug: "government-jobs-zambia",
    title: "Government Jobs Zambia",
    description:
      "Public sector and civil service vacancies across Zambian government ministries and agencies.",
    search: "government",
    employmentType: "" as const,
  },
  {
    slug: "remote-jobs-zambia",
    title: "Remote Jobs Zambia",
    description:
      "Work-from-home and remote-friendly roles available to candidates in Zambia.",
    search: "",
    employmentType: "" as const,
    workArrangement: "remote" as const,
  },
  {
    slug: "internship-opportunities-zambia",
    title: "Internship Opportunities Zambia",
    description:
      "Internships, attachments, and trainee programmes for students and recent graduates.",
    search: "intern",
    employmentType: "internship" as const,
  },
] as const;

export type SeoCategorySlug = (typeof SEO_CATEGORIES)[number]["slug"];

export function getSeoCategory(slug: string) {
  return SEO_CATEGORIES.find((c) => c.slug === slug);
}

export function categoryJobsUrl(cat: (typeof SEO_CATEGORIES)[number]) {
  const params = new URLSearchParams();
  if (cat.search) params.set("search", cat.search);
  if (cat.employmentType) params.set("employment_type", cat.employmentType);
  if ("workArrangement" in cat && cat.workArrangement) {
    params.set("work_arrangement", cat.workArrangement);
  }
  const qs = params.toString();
  return qs ? `/jobs?${qs}` : "/jobs";
}
