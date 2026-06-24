/** Scholarship SEO pages (curated; no live DB feed yet). */

export interface ScholarshipHub {
  slug: string;
  title: string;
  description: string;
  searchHints: string[];
}

export const SCHOLARSHIP_HUBS: ScholarshipHub[] = [
  {
    slug: "grade-12",
    title: "Grade 12 Scholarships Zambia",
    description:
      "Scholarships and bursaries for Grade 12 leavers — local and international opportunities.",
    searchHints: ["bursary", "scholarship", "Grade 12"],
  },
  {
    slug: "university",
    title: "University Scholarships Zambia",
    description: "Undergraduate scholarships for Zambian university students.",
    searchHints: ["university scholarship", "undergraduate bursary"],
  },
  {
    slug: "masters",
    title: "Masters Scholarships Zambia",
    description: "Postgraduate and masters degree funding opportunities.",
    searchHints: ["masters scholarship", "postgraduate funding"],
  },
  {
    slug: "stem",
    title: "STEM Scholarships Zambia",
    description: "Science, technology, engineering, and mathematics scholarships.",
    searchHints: ["STEM scholarship", "engineering bursary"],
  },
  {
    slug: "health",
    title: "Health Sciences Scholarships Zambia",
    description: "Medical, nursing, and public health scholarship programmes.",
    searchHints: ["medical scholarship", "nursing bursary"],
  },
  {
    slug: "international",
    title: "International Scholarships for Zambians",
    description: "Study-abroad scholarships open to Zambian applicants.",
    searchHints: ["international scholarship Zambia"],
  },
];

export function getScholarshipHub(slug: string): ScholarshipHub | undefined {
  return SCHOLARSHIP_HUBS.find((h) => h.slug === slug.toLowerCase());
}
