import { SEO_INDUSTRIES } from "./industries";
import { SEO_LOCATIONS } from "./locations";
import type { SeoComboHub } from "./types";

/** High-value location × industry combinations for long-tail SEO. */
const COMBO_INDUSTRY_SLUGS = [
  "ngo",
  "mining",
  "banking",
  "accounting",
  "engineering",
  "government",
  "healthcare",
  "ict",
  "education",
  "agriculture",
] as const;

const COMBO_LOCATION_SLUGS = [
  "lusaka",
  "kitwe",
  "ndola",
  "livingstone",
  "solwezi",
  "kabwe",
  "chipata",
  "chingola",
  "kalumbila",
  "remote",
] as const;

function buildComboHub(
  industrySlug: (typeof COMBO_INDUSTRY_SLUGS)[number],
  locationSlug: (typeof COMBO_LOCATION_SLUGS)[number],
): SeoComboHub | null {
  const industry = SEO_INDUSTRIES.find((item) => item.slug === industrySlug);
  const location = SEO_LOCATIONS.find((item) => item.slug === locationSlug);
  if (!industry || !location) return null;

  const industryLabel = industry.title.replace(" Zambia", "");
  const locationLabel =
    location.slug === "remote"
      ? "Zambia"
      : location.title.replace("Jobs in ", "");

  const title =
    location.slug === "remote"
      ? `${industryLabel} — Remote`
      : `${industryLabel} in ${locationLabel}`;

  const keyword =
    location.slug === "remote"
      ? `${industry.keyword} remote`
      : `${industry.keyword} ${locationLabel}`;

  const description =
    location.slug === "remote"
      ? `Remote ${industryLabel.toLowerCase()} for Zambian professionals — live listings updated daily.`
      : `${industryLabel} in ${locationLabel} — live vacancies updated daily on ZedApply.`;

  const industryFilter = industry.filters[0];
  const locationFilter =
    location.slug === "remote"
      ? { key: "work_arrangement" as const, value: "remote" }
      : { key: "location" as const, value: location.filterValue };

  const qFilter =
    industryFilter?.key === "q"
      ? [{ key: "q" as const, value: industryFilter.value }]
      : [];

  return {
    kind: "combo",
    slug: `${industrySlug}-jobs-${locationSlug}`,
    title,
    keyword,
    description,
    locationSlug,
    industrySlug,
    filters: [...qFilter, locationFilter],
  };
}

export const SEO_COMBOS: SeoComboHub[] = COMBO_INDUSTRY_SLUGS.flatMap(
  (industrySlug) =>
    COMBO_LOCATION_SLUGS.map((locationSlug) =>
      buildComboHub(industrySlug, locationSlug),
    ).filter((hub): hub is SeoComboHub => hub !== null),
);

export function getSeoCombo(slug: string): SeoComboHub | undefined {
  return SEO_COMBOS.find((hub) => hub.slug === slug.toLowerCase());
}

/** Legacy `/jobs/{location}/{industry}` URL helper. */
export function getLocationIndustryCombo(
  locationSlug: string,
  industrySlug: string,
): (SeoComboHub & { path: string }) | undefined {
  const combo = getSeoCombo(`${industrySlug.toLowerCase()}-jobs-${locationSlug.toLowerCase()}`);
  if (!combo) return undefined;
  return {
    ...combo,
    path: `/jobs/${locationSlug}/${industrySlug}`,
  };
}

/** Static params for legacy combo URLs. */
export function buildLocationIndustryCombos(): Array<
  SeoComboHub & { path: string }
> {
  return SEO_COMBOS.map((combo) => ({
    ...combo,
    path: `/jobs/${combo.locationSlug}/${combo.industrySlug}`,
  }));
}
