/** SEO hub definitions for programmatic location and category landing pages. */

export type { SeoHub as SeoHubLegacy } from "./seo/types";

export {
  CATEGORY_HUBS,
  LOCATION_HUBS,
  getCategoryHub,
  getLocationHub,
} from "./seo/registry";

export interface SeoHub {
  slug: string;
  title: string;
  description: string;
  filterValue: string;
}

export interface CategoryHub extends SeoHub {
  filterKey: "q" | "employment_type" | "work_arrangement";
}
