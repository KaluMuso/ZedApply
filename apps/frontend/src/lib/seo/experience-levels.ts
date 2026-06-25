/** Experience-level filters for programmatic SEO pages. */

import type { EmploymentType, WorkArrangement } from "@/lib/api";

export interface SeoExperienceLevel {
  slug: string;
  name: string;
  /** Maps to GET /jobs?seniority_level= */
  seniorityLevels?: string[];
  employmentType?: EmploymentType;
  workArrangement?: WorkArrangement;
  description: string;
}

export const SEO_EXPERIENCE_LEVELS: SeoExperienceLevel[] = [
  {
    slug: "entry",
    name: "Entry Level",
    seniorityLevels: ["intern", "entry"],
    description: "Entry-level roles for candidates starting their careers",
  },
  {
    slug: "graduate",
    name: "Graduate",
    seniorityLevels: ["intern", "entry"],
    employmentType: "internship",
    description: "Graduate trainee and internship opportunities",
  },
  {
    slug: "mid-level",
    name: "Mid Level",
    seniorityLevels: ["mid"],
    description: "Mid-career professional vacancies",
  },
  {
    slug: "senior",
    name: "Senior",
    seniorityLevels: ["senior", "lead", "executive"],
    description: "Senior and leadership positions",
  },
  {
    slug: "remote",
    name: "Remote",
    workArrangement: "remote",
    description: "Remote and work-from-home friendly roles",
  },
  {
    slug: "contract",
    name: "Contract",
    employmentType: "contract",
    description: "Fixed-term and contract employment",
  },
  {
    slug: "no-experience",
    name: "No Experience",
    seniorityLevels: ["intern", "entry"],
    description: "Jobs that do not require prior work experience",
  },
];

export function getSeoExperienceLevel(slug: string): SeoExperienceLevel | undefined {
  return SEO_EXPERIENCE_LEVELS.find((e) => e.slug === slug.toLowerCase());
}
