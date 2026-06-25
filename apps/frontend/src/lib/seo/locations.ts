/** Zambian towns and districts for programmatic SEO location hubs. */

export interface SeoLocation {
  slug: string;
  name: string;
  /** Value passed to GET /jobs?location= */
  filterValue: string;
  province: string;
}

/** Major towns across all 10 provinces — expandable to 116 districts. */
export const SEO_LOCATIONS: SeoLocation[] = [
  { slug: "lusaka", name: "Lusaka", filterValue: "Lusaka", province: "Lusaka" },
  { slug: "kitwe", name: "Kitwe", filterValue: "Kitwe", province: "Copperbelt" },
  { slug: "ndola", name: "Ndola", filterValue: "Ndola", province: "Copperbelt" },
  { slug: "chingola", name: "Chingola", filterValue: "Chingola", province: "Copperbelt" },
  { slug: "mufulira", name: "Mufulira", filterValue: "Mufulira", province: "Copperbelt" },
  { slug: "luanshya", name: "Luanshya", filterValue: "Luanshya", province: "Copperbelt" },
  { slug: "kalulushi", name: "Kalulushi", filterValue: "Kalulushi", province: "Copperbelt" },
  { slug: "chililabombwe", name: "Chililabombwe", filterValue: "Chililabombwe", province: "Copperbelt" },
  { slug: "livingstone", name: "Livingstone", filterValue: "Livingstone", province: "Southern" },
  { slug: "choma", name: "Choma", filterValue: "Choma", province: "Southern" },
  { slug: "mazabuka", name: "Mazabuka", filterValue: "Mazabuka", province: "Southern" },
  { slug: "monze", name: "Monze", filterValue: "Monze", province: "Southern" },
  { slug: "kabwe", name: "Kabwe", filterValue: "Kabwe", province: "Central" },
  { slug: "kapiri-mposhi", name: "Kapiri Mposhi", filterValue: "Kapiri", province: "Central" },
  { slug: "mkushi", name: "Mkushi", filterValue: "Mkushi", province: "Central" },
  { slug: "chipata", name: "Chipata", filterValue: "Chipata", province: "Eastern" },
  { slug: "petauke", name: "Petauke", filterValue: "Petauke", province: "Eastern" },
  { slug: "katete", name: "Katete", filterValue: "Katete", province: "Eastern" },
  { slug: "kasama", name: "Kasama", filterValue: "Kasama", province: "Northern" },
  { slug: "mbala", name: "Mbala", filterValue: "Mbala", province: "Northern" },
  { slug: "mpika", name: "Mpika", filterValue: "Mpika", province: "Muchinga" },
  { slug: "chinsali", name: "Chinsali", filterValue: "Chinsali", province: "Muchinga" },
  { slug: "nakonde", name: "Nakonde", filterValue: "Nakonde", province: "Muchinga" },
  { slug: "solwezi", name: "Solwezi", filterValue: "Solwezi", province: "North-Western" },
  { slug: "mwinilunga", name: "Mwinilunga", filterValue: "Mwinilunga", province: "North-Western" },
  { slug: "zambezi", name: "Zambezi", filterValue: "Zambezi", province: "North-Western" },
  { slug: "mansa", name: "Mansa", filterValue: "Mansa", province: "Luapula" },
  { slug: "samfya", name: "Samfya", filterValue: "Samfya", province: "Luapula" },
  { slug: "kawambwa", name: "Kawambwa", filterValue: "Kawambwa", province: "Luapula" },
  { slug: "mongu", name: "Mongu", filterValue: "Mongu", province: "Western" },
  { slug: "kaoma", name: "Kaoma", filterValue: "Kaoma", province: "Western" },
  { slug: "senanga", name: "Senanga", filterValue: "Senanga", province: "Western" },
  { slug: "kalomo", name: "Kalomo", filterValue: "Kalomo", province: "Southern" },
  { slug: "sinazongwe", name: "Sinazongwe", filterValue: "Sinazongwe", province: "Southern" },
  { slug: "kafue", name: "Kafue", filterValue: "Kafue", province: "Lusaka" },
  { slug: "chongwe", name: "Chongwe", filterValue: "Chongwe", province: "Lusaka" },
  { slug: "mumbwa", name: "Mumbwa", filterValue: "Mumbwa", province: "Central" },
  { slug: "serenje", name: "Serenje", filterValue: "Serenje", province: "Central" },
  { slug: "lundazi", name: "Lundazi", filterValue: "Lundazi", province: "Eastern" },
  { slug: "nyimba", name: "Nyimba", filterValue: "Nyimba", province: "Eastern" },
  { slug: "mporokoso", name: "Mporokoso", filterValue: "Mporokoso", province: "Northern" },
  { slug: "kaputa", name: "Kaputa", filterValue: "Kaputa", province: "Northern" },
  { slug: "isoka", name: "Isoka", filterValue: "Isoka", province: "Muchinga" },
  { slug: "chama", name: "Chama", filterValue: "Chama", province: "Muchinga" },
  { slug: "kalumbila", name: "Kalumbila", filterValue: "Kalumbila", province: "North-Western" },
  { slug: "kabompo", name: "Kabompo", filterValue: "Kabompo", province: "North-Western" },
  { slug: "nchelenge", name: "Nchelenge", filterValue: "Nchelenge", province: "Luapula" },
  { slug: "chiengi", name: "Chiengi", filterValue: "Chiengi", province: "Luapula" },
  { slug: "remote", name: "Remote", filterValue: "Remote", province: "Nationwide" },
];

export function getSeoLocation(slug: string): SeoLocation | undefined {
  return SEO_LOCATIONS.find((l) => l.slug === slug.toLowerCase());
}
