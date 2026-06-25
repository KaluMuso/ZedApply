import type { EmploymentType, WorkArrangement } from "@/lib/api";
import type { JobsListPreset } from "@/components/jobs/JobsSidebar";
import type { SeoHub, SeoHubFilter, SeoJobsInitialState } from "./types";

function isEmploymentType(value: string): value is EmploymentType {
  return (
    value === "full_time" ||
    value === "part_time" ||
    value === "contract" ||
    value === "freelance" ||
    value === "internship" ||
    value === "temporary"
  );
}

function isWorkArrangement(value: string): value is WorkArrangement {
  return value === "remote" || value === "hybrid" || value === "on_site";
}

function isListPreset(value: string): value is JobsListPreset {
  return (
    value === "all" ||
    value === "saved" ||
    value === "closing" ||
    value === "with_salary" ||
    value === "remote" ||
    value === "full_time"
  );
}

/** Map hub filter definitions to JobsPageClient initial state. */
export function hubFiltersToJobsState(
  filters: SeoHubFilter[],
): SeoJobsInitialState {
  const state: SeoJobsInitialState = {};

  for (const filter of filters) {
    switch (filter.key) {
      case "location":
        state.initialLocation = filter.value;
        break;
      case "q":
        state.initialSearchQuery = filter.value;
        break;
      case "employment_type":
        if (isEmploymentType(filter.value)) {
          state.initialEmploymentType = filter.value;
        }
        break;
      case "work_arrangement":
        if (isWorkArrangement(filter.value)) {
          state.initialWorkArrangement = filter.value;
        }
        break;
      case "list_preset":
        if (isListPreset(filter.value)) {
          state.initialListPreset = filter.value;
        }
        break;
      case "sort":
        if (
          filter.value === "recent" ||
          filter.value === "closing" ||
          filter.value === "relevance"
        ) {
          state.initialSort = filter.value;
        }
        break;
      default:
        break;
    }
  }

  return state;
}

export function hubPath(hub: SeoHub): string {
  switch (hub.kind) {
    case "location":
      return `/jobs/location/${hub.slug}`;
    case "industry":
      return `/jobs/industry/${hub.slug}`;
    case "opportunity":
      return `/opportunities/${hub.slug}`;
    case "experience":
      return `/jobs/experience/${hub.slug}`;
    case "combo":
      return `/explore/${hub.slug}`;
    case "intelligence":
      return `/opportunities/${hub.slug}`;
    default:
      return "/jobs";
  }
}
