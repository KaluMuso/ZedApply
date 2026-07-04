/** Curated SEO landing pages ΓÇö location and skill/category hubs. */

export type SeoLocationLanding = {
  slug: string;
  label: string;
  /** Value sent to GET /jobs?location= */
  query: string;
  description: string;
};

export type SeoCategoryLanding = {
  slug: string;
  label: string;
  /** Value sent to GET /jobs?skills= */
  skill: string;
  description: string;
};

export const SEO_LOCATION_LANDINGS: SeoLocationLanding[] = [
  {
    slug: "lusaka",
    label: "Lusaka",
    query: "Lusaka",
    description: "Open roles in Lusaka ΓÇö finance, NGO, mining suppliers, and corporate HQs.",
  },
  {
    slug: "kitwe",
    label: "Kitwe",
    query: "Kitwe",
    description: "Jobs in Kitwe and the Copperbelt ΓÇö mining, logistics, and retail.",
  },
  {
    slug: "ndola",
    label: "Ndola",
    query: "Ndola",
    description: "Ndola job listings across manufacturing, logistics, and services.",
  },
  {
    slug: "livingstone",
    label: "Livingstone",
    query: "Livingstone",
    description: "Tourism, hospitality, and NGO roles in Livingstone and Southern Province.",
  },
  {
    slug: "kabwe",
    label: "Kabwe",
    query: "Kabwe",
    description: "Central Province openings in Kabwe ΓÇö public sector, retail, and trades.",
  },
  {
    slug: "chipata",
    label: "Chipata",
    query: "Chipata",
    description: "Eastern Province jobs in Chipata ΓÇö agriculture, NGO, and admin roles.",
  },
  {
    slug: "solwezi",
    label: "Solwezi",
    query: "Solwezi",
    description: "North-Western Province roles in Solwezi ΓÇö mining support and services.",
  },
  {
    slug: "kasama",
    label: "Kasama",
    query: "Kasama",
    description: "Northern Province jobs in Kasama ΓÇö NGO, health, and public sector.",
  },
  // Cities below complete the 16-city SEO registry (lib/seo/locations.ts) so
  // every /jobs/location/* URL the hubs sitemap emits actually builds --
  // previously 7 registry cities 404'd straight from the sitemap.
  {
    slug: "mansa",
    label: "Mansa",
    query: "Mansa",
    description: "Luapula Province jobs in Mansa -- public sector, NGO, and services.",
  },
  {
    slug: "chingola",
    label: "Chingola",
    query: "Chingola",
    description: "Copperbelt roles in Chingola -- mining, engineering, and trades.",
  },
  {
    slug: "kalumbila",
    label: "Kalumbila",
    query: "Kalumbila",
    description: "North-Western Province jobs around the Kalumbila mine -- technical and support roles.",
  },
  {
    slug: "mongu",
    label: "Mongu",
    query: "Mongu",
    description: "Western Province jobs in Mongu -- education, health, and NGO programmes.",
  },
  {
    slug: "luanshya",
    label: "Luanshya",
    query: "Luanshya",
    description: "Copperbelt openings in Luanshya -- mining support, retail, and services.",
  },
  {
    slug: "mazabuka",
    label: "Mazabuka",
    query: "Mazabuka",
    description: "Southern Province jobs in Mazabuka -- agribusiness, sugar, and logistics.",
  },
  {
    slug: "kapiri-mposhi",
    label: "Kapiri Mposhi",
    query: "Kapiri Mposhi",
    description: "Central Province roles in Kapiri Mposhi -- transport, logistics, and trades.",
  },
  {
    slug: "remote",
    label: "Remote",
    query: "Remote",
    description: "Remote-friendly roles you can do from anywhere in Zambia.",
  },
];

export const SEO_CATEGORY_LANDINGS: SeoCategoryLanding[] = [
  {
    slug: "accounting",
    label: "Accounting",
    skill: "accounting",
    description: "Accountant, bookkeeper, and finance officer roles across Zambia.",
  },
  {
    slug: "sales",
    label: "Sales",
    skill: "sales",
    description: "Sales representative and business development jobs in Zambia.",
  },
  {
    slug: "marketing",
    label: "Marketing",
    skill: "marketing",
    description: "Marketing, communications, and brand roles on the Zed Apply feed.",
  },
  {
    slug: "finance",
    label: "Finance",
    skill: "finance",
    description: "Finance analyst, treasury, and banking jobs in Zambia.",
  },
  {
    slug: "engineering",
    label: "Engineering",
    skill: "engineering",
    description: "Engineering vacancies ΓÇö civil, mechanical, electrical, and more.",
  },
  {
    slug: "it",
    label: "IT",
    skill: "it",
    description: "Software, support, and infrastructure IT jobs in Zambia.",
  },
  {
    slug: "nursing",
    label: "Nursing",
    skill: "nursing",
    description: "Nurse, clinician, and healthcare support roles nationwide.",
  },
  {
    slug: "teaching",
    label: "Teaching",
    skill: "teaching",
    description: "Teacher and lecturer openings in schools and colleges.",
  },
  {
    slug: "construction",
    label: "Construction",
    skill: "construction",
    description: "Construction, site, and project roles across Zambia.",
  },
  {
    slug: "mining",
    label: "Mining",
    skill: "mining",
    description: "Mining operations, geology, and mine-services vacancies.",
  },
  {
    slug: "ngo",
    label: "NGO",
    skill: "ngo",
    description: "Development, programme, and NGO sector jobs in Zambia.",
  },
  {
    slug: "human-resources",
    label: "Human Resources",
    skill: "human resources",
    description: "HR officer, recruiter, and people-ops roles.",
  },
  {
    slug: "logistics",
    label: "Logistics",
    skill: "logistics",
    description: "Supply chain, warehouse, and transport jobs.",
  },
  {
    slug: "agriculture",
    label: "Agriculture",
    skill: "agriculture",
    description: "Agribusiness, farm management, and extension roles.",
  },
  {
    slug: "data-analysis",
    label: "Data Analysis",
    skill: "data analysis",
    description: "Analyst, BI, and data roles on the Zambian job market.",
  },
];

const locationBySlug = new Map(
  SEO_LOCATION_LANDINGS.map((entry) => [entry.slug, entry] as const),
);

const categoryBySlug = new Map(
  SEO_CATEGORY_LANDINGS.map((entry) => [entry.slug, entry] as const),
);

export function getLocationLanding(slug: string): SeoLocationLanding | null {
  return locationBySlug.get(slug.toLowerCase()) ?? null;
}

export function getCategoryLanding(slug: string): SeoCategoryLanding | null {
  return categoryBySlug.get(slug.toLowerCase()) ?? null;
}

export function locationPageTitle(label: string): string {
  return `Jobs in ${label}, Zambia`;
}

export function categoryPageTitle(label: string): string {
  return `${label} jobs in Zambia`;
}

export function locationPageDescription(entry: SeoLocationLanding): string {
  return `${entry.description} Browse ${entry.label} listings on Zed Apply and upload your CV for AI matching.`;
}

export function categoryPageDescription(entry: SeoCategoryLanding): string {
  return `${entry.description} Filter live ${entry.label.toLowerCase()} listings and get WhatsApp digests on Zed Apply.`;
}