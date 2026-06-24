/** SEO hub definitions — canonical data lives in ./seo/registry. */

export type { SeoHub, CategoryHub } from "./seo/types";

export {
  CATEGORY_HUBS,
  LOCATION_HUBS,
  getCategoryHub,
  getLocationHub,
} from "./seo/registry";
