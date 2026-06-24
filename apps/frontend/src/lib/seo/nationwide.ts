/** Nationwide Zambia SEO pages (not tied to a single town). */

import type { EmploymentType, WorkArrangement } from "@/lib/api";

export interface NationwideHub {
  slug: string;
  title: string;
  description: string;
  searchTerm?: string;
  employmentType?: EmploymentType;
  workArrangement?: WorkArrangement;
  seniorityLevels?: string[];
  hasSalary?: boolean;
  sort?: "relevance" | "recent" | "closing";
}

export const NATIONWIDE_HUBS: NationwideHub[] = [
  {
    slug: "ngo-jobs-zambia",
    title: "NGO Jobs Zambia",
    description: "Latest NGO and development sector vacancies across Zambia.",
    searchTerm: "NGO",
  },
  {
    slug: "graduate-jobs-zambia",
    title: "Graduate Jobs Zambia",
    description: "Entry-level and graduate trainee roles for recent graduates.",
    employmentType: "internship",
  },
  {
    slug: "graduate-accounting",
    title: "Graduate Accounting Jobs Zambia",
    description: "Graduate trainee and entry-level accounting roles nationwide.",
    searchTerm: "graduate accounting",
    seniorityLevels: ["intern", "entry"],
  },
  {
    slug: "accounting-jobs-zambia",
    title: "Accounting Jobs Zambia",
    description: "Accountant, auditor, and finance roles — Lusaka, Copperbelt, and nationwide.",
    searchTerm: "accounting",
  },
  {
    slug: "engineering-jobs-zambia",
    title: "Engineering Jobs Zambia",
    description: "Civil, electrical, mechanical, and mining engineering vacancies.",
    searchTerm: "engineering",
  },
  {
    slug: "government-jobs-zambia",
    title: "Government Jobs Zambia",
    description: "Public sector and government ministry vacancies.",
    searchTerm: "government",
  },
  {
    slug: "remote-jobs-zambia",
    title: "Remote Jobs Zambia",
    description: "Remote and hybrid-friendly jobs for Zambian professionals.",
    workArrangement: "remote",
  },
  {
    slug: "internship-opportunities-zambia",
    title: "Internship Opportunities Zambia",
    description: "Internships and attachments for students and recent graduates.",
    employmentType: "internship",
  },
  {
    slug: "highest-paying-jobs",
    title: "Highest Paying Jobs Zambia",
    description: "Vacancies with disclosed salary ranges across Zambia.",
    hasSalary: true,
    sort: "recent",
  },
  {
    slug: "no-experience-jobs",
    title: "No Experience Jobs Zambia",
    description: "Entry-level roles that do not require prior work experience.",
    seniorityLevels: ["intern", "entry"],
    sort: "recent",
  },
  {
    slug: "fastest-filling-jobs",
    title: "Fastest Filling Jobs Zambia",
    description: "Roles closing soon — apply before the deadline.",
    sort: "closing",
  },
  {
    slug: "mining-jobs-zambia",
    title: "Mining Jobs Zambia",
    description: "Mining and extractives vacancies across the Copperbelt and North-Western.",
    searchTerm: "mining",
  },
  {
    slug: "banking-jobs-zambia",
    title: "Banking Jobs Zambia",
    description: "Banking and financial services roles nationwide.",
    searchTerm: "banking",
  },
  {
    slug: "ict-jobs-zambia",
    title: "ICT Jobs Zambia",
    description: "Software, IT support, and technology roles across Zambia.",
    searchTerm: "ICT",
  },
  {
    slug: "entry-level-jobs",
    title: "Entry Level Jobs Zambia",
    description: "Entry-level roles for candidates starting their careers.",
    seniorityLevels: ["intern", "entry"],
    sort: "recent",
  },
  {
    slug: "mid-level-jobs",
    title: "Mid Level Jobs Zambia",
    description: "Mid-career professional vacancies across Zambia.",
    seniorityLevels: ["mid"],
    sort: "recent",
  },
  {
    slug: "senior-jobs",
    title: "Senior Jobs Zambia",
    description: "Senior and leadership positions nationwide.",
    seniorityLevels: ["senior", "lead", "executive"],
    sort: "recent",
  },
  {
    slug: "contract-jobs",
    title: "Contract Jobs Zambia",
    description: "Fixed-term and contract employment opportunities.",
    employmentType: "contract",
    sort: "recent",
  },
];

export function getNationwideHub(slug: string): NationwideHub | undefined {
  return NATIONWIDE_HUBS.find((h) => h.slug === slug.toLowerCase());
}
