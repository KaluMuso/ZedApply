/** Internship category SEO pages. */

export interface InternshipCategoryHub {
  slug: string;
  title: string;
  description: string;
  searchTerm?: string;
}

export const INTERNSHIP_CATEGORY_HUBS: InternshipCategoryHub[] = [
  {
    slug: "engineering",
    title: "Engineering Internships Zambia",
    description: "Engineering attachments and internships for students and graduates.",
    searchTerm: "engineering",
  },
  {
    slug: "accounting",
    title: "Accounting Internships Zambia",
    description: "Accounting and finance internship programmes across Zambia.",
    searchTerm: "accounting",
  },
  {
    slug: "ict",
    title: "ICT Internships Zambia",
    description: "Software and IT internship opportunities for tech students.",
    searchTerm: "ICT",
  },
  {
    slug: "banking",
    title: "Banking Internships Zambia",
    description: "Bank graduate trainee and internship programmes.",
    searchTerm: "banking",
  },
  {
    slug: "ngo",
    title: "NGO Internships Zambia",
    description: "Development sector internships with NGOs and aid organisations.",
    searchTerm: "NGO",
  },
  {
    slug: "mining",
    title: "Mining Internships Zambia",
    description: "Mining industry attachments on the Copperbelt and beyond.",
    searchTerm: "mining",
  },
  {
    slug: "healthcare",
    title: "Healthcare Internships Zambia",
    description: "Clinical and public health internship placements.",
    searchTerm: "health",
  },
  {
    slug: "marketing",
    title: "Marketing Internships Zambia",
    description: "Marketing and communications internship roles.",
    searchTerm: "marketing",
  },
  {
    slug: "law",
    title: "Legal Internships Zambia",
    description: "Law firm and legal department internship programmes.",
    searchTerm: "legal",
  },
  {
    slug: "agriculture",
    title: "Agriculture Internships Zambia",
    description: "Agribusiness and farming sector attachments.",
    searchTerm: "agriculture",
  },
];

export function getInternshipCategoryHub(slug: string): InternshipCategoryHub | undefined {
  return INTERNSHIP_CATEGORY_HUBS.find((h) => h.slug === slug.toLowerCase());
}
