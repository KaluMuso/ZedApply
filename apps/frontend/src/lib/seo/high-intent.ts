/** High-intent SEO landing pages (closing soon, highest paying, etc.). */

import type { EmploymentType, WorkArrangement } from "@/lib/api";

export interface HighIntentHub {
  slug: string;
  title: string;
  description: string;
  path: string;
  initialSort?: "relevance" | "recent" | "closing";
  initialSearchQuery?: string;
  initialEmploymentType?: EmploymentType;
  initialWorkArrangement?: WorkArrangement;
  initialHasSalary?: boolean;
  initialSeniorityLevels?: string[];
}

export const HIGH_INTENT_HUBS: HighIntentHub[] = [
  {
    slug: "top-jobs-today",
    title: "Top Jobs Today in Zambia",
    description: "Latest job postings on ZedApply — updated hourly from live listings.",
    path: "/jobs/category/top-jobs-today",
    initialSort: "recent",
  },
  {
    slug: "most-applied-jobs",
    title: "Most Applied Jobs Zambia",
    description: "Roles Zambian job seekers are saving and applying to most this week.",
    path: "/jobs/category/most-applied-jobs",
    initialSort: "recent",
  },
  {
    slug: "fastest-closing-jobs",
    title: "Jobs Closing Soon Zambia",
    description: "Apply before the deadline — fastest-closing opportunities on ZedApply.",
    path: "/jobs/category/fastest-closing-jobs",
    initialSort: "closing",
  },
  {
    slug: "highest-paying-jobs",
    title: "Highest Paying Jobs Zambia",
    description: "Vacancies with disclosed salary ranges — filter roles that publish pay.",
    path: "/jobs/zambia/highest-paying-jobs",
    initialHasSalary: true,
    initialSort: "recent",
  },
  {
    slug: "no-experience-jobs",
    title: "No Experience Jobs Zambia",
    description: "Entry-level roles for candidates without prior work experience.",
    path: "/jobs/zambia/no-experience-jobs",
    initialSeniorityLevels: ["intern", "entry"],
    initialSort: "recent",
  },
  {
    slug: "fastest-filling-jobs",
    title: "Fastest Filling Jobs Zambia",
    description: "Popular roles with approaching deadlines — apply before they close.",
    path: "/jobs/zambia/fastest-filling-jobs",
    initialSort: "closing",
  },
];

export function getHighIntentHub(slug: string): HighIntentHub | undefined {
  return HIGH_INTENT_HUBS.find((h) => h.slug === slug.toLowerCase());
}
