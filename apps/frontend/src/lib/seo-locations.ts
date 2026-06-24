/** SEO location landing pages — canonical Zambian cities for programmatic SEO. */
export const SEO_LOCATIONS = [
  { slug: "lusaka", name: "Lusaka", province: "Lusaka Province" },
  { slug: "kitwe", name: "Kitwe", province: "Copperbelt" },
  { slug: "ndola", name: "Ndola", province: "Copperbelt" },
  { slug: "livingstone", name: "Livingstone", province: "Southern" },
  { slug: "kabwe", name: "Kabwe", province: "Central" },
  { slug: "chipata", name: "Chipata", province: "Eastern" },
  { slug: "solwezi", name: "Solwezi", province: "North-Western" },
  { slug: "mansa", name: "Mansa", province: "Luapula" },
  { slug: "kasama", name: "Kasama", province: "Northern" },
  { slug: "remote", name: "Remote", province: "Zambia" },
] as const;

export type SeoLocationSlug = (typeof SEO_LOCATIONS)[number]["slug"];

export function getSeoLocation(slug: string) {
  return SEO_LOCATIONS.find((l) => l.slug === slug);
}

export function locationJobsUrl(slug: string) {
  const loc = getSeoLocation(slug);
  if (!loc) return "/jobs";
  if (slug === "remote") return "/jobs?work_arrangement=remote";
  return `/jobs?location=${encodeURIComponent(loc.name)}`;
}
