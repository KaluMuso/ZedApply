/** Industry verticals for programmatic SEO hub pages. */

export interface SeoIndustry {
  slug: string;
  name: string;
  /** Search term for GET /jobs?search= */
  searchTerm: string;
  description: string;
}

export const SEO_INDUSTRIES: SeoIndustry[] = [
  { slug: "ngo", name: "NGO", searchTerm: "NGO", description: "NGO and development sector roles" },
  { slug: "mining", name: "Mining", searchTerm: "mining", description: "Mining and extractives vacancies" },
  { slug: "government", name: "Government", searchTerm: "government", description: "Public sector and civil service jobs" },
  { slug: "education", name: "Education", searchTerm: "education", description: "Teaching and academic positions" },
  { slug: "banking", name: "Banking", searchTerm: "banking", description: "Banking and financial services roles" },
  { slug: "ict", name: "ICT", searchTerm: "ICT", description: "Information technology and software jobs" },
  { slug: "agriculture", name: "Agriculture", searchTerm: "agriculture", description: "Farming and agribusiness opportunities" },
  { slug: "healthcare", name: "Healthcare", searchTerm: "health", description: "Healthcare and medical vacancies" },
  { slug: "construction", name: "Construction", searchTerm: "construction", description: "Construction and engineering trades" },
  { slug: "hospitality", name: "Hospitality", searchTerm: "hospitality", description: "Hotels, tourism, and catering jobs" },
  { slug: "retail", name: "Retail", searchTerm: "retail", description: "Retail and sales positions" },
  { slug: "manufacturing", name: "Manufacturing", searchTerm: "manufacturing", description: "Factory and production roles" },
  { slug: "logistics", name: "Logistics", searchTerm: "logistics", description: "Transport, warehousing, and supply chain" },
  { slug: "legal", name: "Legal", searchTerm: "legal", description: "Legal and compliance vacancies" },
  { slug: "media", name: "Media", searchTerm: "media", description: "Media, communications, and journalism" },
  { slug: "energy", name: "Energy", searchTerm: "energy", description: "Power, utilities, and renewable energy" },
  { slug: "telecommunications", name: "Telecommunications", searchTerm: "telecom", description: "Telecom and network operations" },
  { slug: "accounting", name: "Accounting", searchTerm: "accounting", description: "Accounting, audit, and finance roles" },
  { slug: "engineering", name: "Engineering", searchTerm: "engineering", description: "Engineering across all disciplines" },
  { slug: "security", name: "Security", searchTerm: "security", description: "Security and protective services" },
];

export function getSeoIndustry(slug: string): SeoIndustry | undefined {
  return SEO_INDUSTRIES.find((i) => i.slug === slug.toLowerCase());
}
