import type { EmploymentType, WorkArrangement } from "@/lib/api";

/** Maps SEO hub config to JobsPageClient initial filter props. */
export interface JobsFilterProps {
  initialLocation?: string;
  initialSearchQuery?: string;
  initialEmploymentType?: EmploymentType;
  initialWorkArrangement?: WorkArrangement;
  initialSort?: "relevance" | "recent" | "closing";
  initialHasSalary?: boolean;
  initialSeniorityLevels?: string[];
}

export function buildJobsFilterProps(input: {
  locationFilter?: string;
  searchTerm?: string;
  employmentType?: EmploymentType;
  workArrangement?: WorkArrangement;
  seniorityLevels?: string[];
  hasSalary?: boolean;
  sort?: "relevance" | "recent" | "closing";
}): JobsFilterProps {
  return {
    ...(input.locationFilter ? { initialLocation: input.locationFilter } : {}),
    ...(input.searchTerm ? { initialSearchQuery: input.searchTerm } : {}),
    ...(input.employmentType ? { initialEmploymentType: input.employmentType } : {}),
    ...(input.workArrangement ? { initialWorkArrangement: input.workArrangement } : {}),
    ...(input.seniorityLevels?.length
      ? { initialSeniorityLevels: input.seniorityLevels }
      : {}),
    ...(input.hasSalary ? { initialHasSalary: true } : {}),
    ...(input.sort ? { initialSort: input.sort } : {}),
  };
}
