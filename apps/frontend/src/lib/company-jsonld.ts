import type { CompanyPublic } from "@/lib/companies-api";
import { SITE_URL } from "@/lib/site-metadata";

/** Schema.org Organization for public company profile pages. */
export function buildOrganizationJsonLd(company: CompanyPublic): Record<string, unknown> {
  const sameAs = [company.website, company.linkedin_url, company.facebook_url].filter(
    (url): url is string => Boolean(url),
  );
  return {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: company.name,
    url: `${SITE_URL}/companies/${company.slug}`,
    ...(company.summary ? { description: company.summary.slice(0, 500) } : {}),
    ...(company.industry ? { industry: company.industry } : {}),
    ...(sameAs.length > 0 ? { sameAs } : {}),
  };
}
