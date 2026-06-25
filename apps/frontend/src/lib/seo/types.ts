/** Shared types for programmatic SEO hub pages. */

import type { EmploymentType, WorkArrangement } from "@/lib/api";
import type { JobsListPreset } from "@/components/jobs/JobsSidebar";

export type SeoFilterKey =
  | "q"
  | "location"
  | "employment_type"
  | "work_arrangement"
  | "list_preset"
  | "sort";

export interface SeoHubFilter {
  key: SeoFilterKey;
  value: string;
}

export interface SeoHubBase {
  slug: string;
  title: string;
  description: string;
  /** Primary keyword target for reporting. */
  keyword: string;
  filters: SeoHubFilter[];
}

export interface SeoLocationHub extends SeoHubBase {
  kind: "location";
  filterValue: string;
}

export interface SeoIndustryHub extends SeoHubBase {
  kind: "industry";
}

export interface SeoOpportunityHub extends SeoHubBase {
  kind: "opportunity";
}

export interface SeoExperienceHub extends SeoHubBase {
  kind: "experience";
}

export interface SeoComboHub extends SeoHubBase {
  kind: "combo";
  locationSlug: string;
  industrySlug: string;
}

export interface SeoIntelligenceHub extends SeoHubBase {
  kind: "intelligence";
}

export type SeoHub =
  | SeoLocationHub
  | SeoIndustryHub
  | SeoOpportunityHub
  | SeoExperienceHub
  | SeoComboHub
  | SeoIntelligenceHub;

export interface SeoJobsInitialState {
  initialLocation?: string;
  initialSearchQuery?: string;
  initialEmploymentType?: EmploymentType;
  initialWorkArrangement?: WorkArrangement;
  initialListPreset?: JobsListPreset;
  initialSort?: "relevance" | "recent" | "closing";
}

export interface SeoBreadcrumbItem {
  name: string;
  path: string;
}

export interface SeoFaqItem {
  question: string;
  answer: string;
}
