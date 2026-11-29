export const INSTITUTION_NAV = [
  {
    slug: "dashboard",
    href: "/institutions/dashboard",
    label: "Overview",
    description: "Cohort progress and placement outcomes",
  },
] as const;

export type InstitutionSection = (typeof INSTITUTION_NAV)[number]["slug"];

export function institutionSectionFromPath(pathname: string): InstitutionSection {
  if (pathname.includes("/cohorts")) return "dashboard";
  return "dashboard";
}
