/** Backward-compatible re-exports; expanded taxonomy lives in ./seo/. */

export type { SeoHub as SeoHubLegacy, SeoHub } from "./seo/types";

export {
  CATEGORY_HUBS,
  LOCATION_HUBS,
  getCategoryHub,
  getLocationHub,
} from "./seo/registry";

export { NATIONWIDE_HUBS } from "./seo/nationwide";
