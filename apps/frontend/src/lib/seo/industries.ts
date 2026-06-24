import type { SeoIndustryHub } from "./types";

/** Industry hub pages — keyword-targeted job collections. */
export const SEO_INDUSTRIES: SeoIndustryHub[] = [
  {
    kind: "industry",
    slug: "ngo",
    title: "NGO Jobs Zambia",
    keyword: "NGO jobs Zambia",
    description:
      "Latest NGO and development sector vacancies across Zambia — matched to your CV on ZedApply.",
    filters: [{ key: "q", value: "NGO" }],
  },
  {
    kind: "industry",
    slug: "mining",
    title: "Mining Jobs Zambia",
    keyword: "mining jobs Zambia",
    description:
      "Mining, geology, and extractives roles on the Copperbelt, North-Western Province, and nationwide.",
    filters: [{ key: "q", value: "mining" }],
  },
  {
    kind: "industry",
    slug: "banking",
    title: "Banking Jobs Zambia",
    keyword: "banking jobs Zambia",
    description:
      "Banking, microfinance, and fintech vacancies — Lusaka, Copperbelt, and nationwide.",
    filters: [{ key: "q", value: "banking" }],
  },
  {
    kind: "industry",
    slug: "accounting",
    title: "Accounting Jobs Zambia",
    keyword: "accounting jobs Zambia",
    description:
      "Accountant, auditor, and finance roles — Lusaka, Copperbelt, and nationwide.",
    filters: [{ key: "q", value: "accounting" }],
  },
  {
    kind: "industry",
    slug: "agriculture",
    title: "Agriculture Jobs Zambia",
    keyword: "agriculture jobs Zambia",
    description:
      "Agribusiness, farm management, and extension roles across Zambia's provinces.",
    filters: [{ key: "q", value: "agriculture" }],
  },
  {
    kind: "industry",
    slug: "education",
    title: "Education Jobs Zambia",
    keyword: "education jobs Zambia",
    description:
      "Teaching, lecturing, and school administration vacancies across Zambia.",
    filters: [{ key: "q", value: "education" }],
  },
  {
    kind: "industry",
    slug: "engineering",
    title: "Engineering Jobs Zambia",
    keyword: "engineering jobs Zambia",
    description:
      "Civil, electrical, mechanical, and mining engineering vacancies in Zambia.",
    filters: [{ key: "q", value: "engineering" }],
  },
  {
    kind: "industry",
    slug: "healthcare",
    title: "Healthcare Jobs Zambia",
    keyword: "healthcare jobs Zambia",
    description:
      "Nursing, clinical, pharmacy, and public health roles — hospitals and NGOs nationwide.",
    filters: [{ key: "q", value: "healthcare" }],
  },
  {
    kind: "industry",
    slug: "government",
    title: "Government Jobs Zambia",
    keyword: "government jobs Zambia",
    description:
      "Public sector and government ministry vacancies — civil service and parastatal roles.",
    filters: [{ key: "q", value: "government" }],
  },
  {
    kind: "industry",
    slug: "ict",
    title: "ICT Jobs Zambia",
    keyword: "ICT jobs Zambia",
    description:
      "Software, IT support, data, and digital roles for Zambian tech professionals.",
    filters: [{ key: "q", value: "ICT" }],
  },
  {
    kind: "industry",
    slug: "construction",
    title: "Construction Jobs Zambia",
    keyword: "construction jobs Zambia",
    description:
      "Construction, quantity surveying, and site management vacancies nationwide.",
    filters: [{ key: "q", value: "construction" }],
  },
  {
    kind: "industry",
    slug: "logistics",
    title: "Logistics Jobs Zambia",
    keyword: "logistics jobs Zambia",
    description:
      "Supply chain, warehousing, and transport roles — Lusaka and border towns.",
    filters: [{ key: "q", value: "logistics" }],
  },
  {
    kind: "industry",
    slug: "retail",
    title: "Retail Jobs Zambia",
    keyword: "retail jobs Zambia",
    description:
      "Retail, merchandising, and store management openings across Zambia.",
    filters: [{ key: "q", value: "retail" }],
  },
  {
    kind: "industry",
    slug: "tourism",
    title: "Tourism Jobs Zambia",
    keyword: "tourism jobs Zambia",
    description:
      "Hospitality, travel, and lodge roles — Livingstone, Lusaka, and national parks.",
    filters: [{ key: "q", value: "tourism" }],
  },
  {
    kind: "industry",
    slug: "manufacturing",
    title: "Manufacturing Jobs Zambia",
    keyword: "manufacturing jobs Zambia",
    description:
      "Factory, production, and quality roles in Zambia's industrial hubs.",
    filters: [{ key: "q", value: "manufacturing" }],
  },
];

export function getSeoIndustry(slug: string): SeoIndustryHub | undefined {
  return SEO_INDUSTRIES.find((hub) => hub.slug === slug.toLowerCase());
}
