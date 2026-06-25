import type { SeoExperienceHub } from "./types";

/** Experience-level and work-style hub pages. */
export const SEO_EXPERIENCE_LEVELS: SeoExperienceHub[] = [
  {
    kind: "experience",
    slug: "entry-level",
    title: "Entry Level Jobs Zambia",
    keyword: "entry level jobs Zambia",
    description:
      "Entry-level roles for candidates starting their careers in Zambia.",
    filters: [{ key: "q", value: "entry level" }],
  },
  {
    kind: "experience",
    slug: "fresh-graduate",
    title: "Fresh Graduate Jobs Zambia",
    keyword: "fresh graduate jobs Zambia",
    description:
      "Roles suited to fresh graduates and first-time job seekers in Zambia.",
    filters: [{ key: "q", value: "fresh graduate" }],
  },
  {
    kind: "experience",
    slug: "experienced",
    title: "Experienced Professional Jobs Zambia",
    keyword: "experienced jobs Zambia",
    description:
      "Mid-career and senior professional vacancies across Zambia.",
    filters: [{ key: "q", value: "senior" }],
  },
  {
    kind: "experience",
    slug: "executive",
    title: "Executive Jobs Zambia",
    keyword: "executive jobs Zambia",
    description:
      "Director, manager, and C-suite leadership roles in Zambia.",
    filters: [{ key: "q", value: "executive" }],
  },
  {
    kind: "experience",
    slug: "remote",
    title: "Remote Jobs Zambia",
    keyword: "remote jobs Zambia",
    description:
      "Remote and hybrid-friendly jobs for Zambian professionals.",
    filters: [{ key: "work_arrangement", value: "remote" }],
  },
  {
    kind: "experience",
    slug: "part-time",
    title: "Part Time Jobs Zambia",
    keyword: "part time jobs Zambia",
    description:
      "Part-time and flexible-hour roles across Zambia.",
    filters: [{ key: "employment_type", value: "part_time" }],
  },
  {
    kind: "experience",
    slug: "contract",
    title: "Contract Jobs Zambia",
    keyword: "contract jobs Zambia",
    description:
      "Fixed-term and contract vacancies for project-based work in Zambia.",
    filters: [{ key: "employment_type", value: "contract" }],
  },
];

export function getSeoExperience(slug: string): SeoExperienceHub | undefined {
  return SEO_EXPERIENCE_LEVELS.find((hub) => hub.slug === slug.toLowerCase());
}
