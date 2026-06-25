import type { SeoLocationHub } from "./types";

/** Zambia cities and districts for location hub pages. */
export const SEO_LOCATIONS: SeoLocationHub[] = [
  {
    kind: "location",
    slug: "lusaka",
    title: "Jobs in Lusaka",
    keyword: "jobs in Lusaka",
    description:
      "Find jobs in Lusaka, Zambia — accounting, engineering, NGO, government, and graduate roles updated daily on ZedApply.",
    filterValue: "Lusaka",
    filters: [{ key: "location", value: "Lusaka" }],
  },
  {
    kind: "location",
    slug: "kitwe",
    title: "Jobs in Kitwe",
    keyword: "jobs in Kitwe",
    description:
      "Browse Kitwe job openings on the Copperbelt — mining, logistics, retail, and professional roles on ZedApply.",
    filterValue: "Kitwe",
    filters: [{ key: "location", value: "Kitwe" }],
  },
  {
    kind: "location",
    slug: "ndola",
    title: "Jobs in Ndola",
    keyword: "jobs in Ndola",
    description:
      "Discover Ndola vacancies — corporate, industrial, and public-sector opportunities across Zambia.",
    filterValue: "Ndola",
    filters: [{ key: "location", value: "Ndola" }],
  },
  {
    kind: "location",
    slug: "livingstone",
    title: "Jobs in Livingstone",
    keyword: "jobs in Livingstone",
    description:
      "Tourism, hospitality, and professional jobs in Livingstone — apply with AI-matched CV insights on ZedApply.",
    filterValue: "Livingstone",
    filters: [{ key: "location", value: "Livingstone" }],
  },
  {
    kind: "location",
    slug: "kabwe",
    title: "Jobs in Kabwe",
    keyword: "jobs in Kabwe",
    description:
      "Kabwe job listings — local employers and national recruiters hiring in Central Province.",
    filterValue: "Kabwe",
    filters: [{ key: "location", value: "Kabwe" }],
  },
  {
    kind: "location",
    slug: "chipata",
    title: "Jobs in Chipata",
    keyword: "jobs in Chipata",
    description:
      "Eastern Province roles in Chipata — NGO, agriculture, and graduate opportunities on ZedApply.",
    filterValue: "Chipata",
    filters: [{ key: "location", value: "Chipata" }],
  },
  {
    kind: "location",
    slug: "solwezi",
    title: "Jobs in Solwezi",
    keyword: "jobs in Solwezi",
    description:
      "North-Western Province jobs in Solwezi — mining support, trades, and office roles.",
    filterValue: "Solwezi",
    filters: [{ key: "location", value: "Solwezi" }],
  },
  {
    kind: "location",
    slug: "mansa",
    title: "Jobs in Mansa",
    keyword: "jobs in Mansa",
    description:
      "Luapula Province vacancies in Mansa — public sector, NGO, and private employers.",
    filterValue: "Mansa",
    filters: [{ key: "location", value: "Mansa" }],
  },
  {
    kind: "location",
    slug: "kasama",
    title: "Jobs in Kasama",
    keyword: "jobs in Kasama",
    description:
      "Northern Province jobs in Kasama — agriculture, education, and public-sector openings.",
    filterValue: "Kasama",
    filters: [{ key: "location", value: "Kasama" }],
  },
  {
    kind: "location",
    slug: "chingola",
    title: "Jobs in Chingola",
    keyword: "jobs in Chingola",
    description:
      "Copperbelt mining and support roles in Chingola — updated daily on ZedApply.",
    filterValue: "Chingola",
    filters: [{ key: "location", value: "Chingola" }],
  },
  {
    kind: "location",
    slug: "kalumbila",
    title: "Jobs in Kalumbila",
    keyword: "jobs in Kalumbila",
    description:
      "Mining and contractor vacancies in Kalumbila, North-Western Province.",
    filterValue: "Kalumbila",
    filters: [{ key: "location", value: "Kalumbila" }],
  },
  {
    kind: "location",
    slug: "mongu",
    title: "Jobs in Mongu",
    keyword: "jobs in Mongu",
    description:
      "Western Province opportunities in Mongu — NGO, agriculture, and government roles.",
    filterValue: "Mongu",
    filters: [{ key: "location", value: "Mongu" }],
  },
  {
    kind: "location",
    slug: "luanshya",
    title: "Jobs in Luanshya",
    keyword: "jobs in Luanshya",
    description:
      "Copperbelt jobs in Luanshya — mining, manufacturing, and retail vacancies.",
    filterValue: "Luanshya",
    filters: [{ key: "location", value: "Luanshya" }],
  },
  {
    kind: "location",
    slug: "mazabuka",
    title: "Jobs in Mazabuka",
    keyword: "jobs in Mazabuka",
    description:
      "Southern Province roles in Mazabuka — agriculture, sugar industry, and logistics.",
    filterValue: "Mazabuka",
    filters: [{ key: "location", value: "Mazabuka" }],
  },
  {
    kind: "location",
    slug: "kapiri-mposhi",
    title: "Jobs in Kapiri Mposhi",
    keyword: "jobs in Kapiri Mposhi",
    description:
      "Central Province vacancies in Kapiri Mposhi — transport hub and public-sector roles.",
    filterValue: "Kapiri",
    filters: [{ key: "location", value: "Kapiri" }],
  },
  {
    kind: "location",
    slug: "remote",
    title: "Remote Jobs Zambia",
    keyword: "remote jobs Zambia",
    description:
      "Work-from-home and remote-friendly roles for Zambian professionals — filter remote jobs on ZedApply.",
    filterValue: "Remote",
    filters: [{ key: "work_arrangement", value: "remote" }],
  },
];

export function getSeoLocation(slug: string): SeoLocationHub | undefined {
  return SEO_LOCATIONS.find((hub) => hub.slug === slug.toLowerCase());
}
