/** Structured data helpers for programmatic SEO pages. */

import { SITE_URL } from "./site-metadata";

export interface BreadcrumbItem {
  name: string;
  path: string;
}

export function buildBreadcrumbJsonLd(items: BreadcrumbItem[]) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: item.name,
      item: `${SITE_URL}${item.path}`,
    })),
  };
}

export function buildCollectionPageJsonLd(input: {
  name: string;
  description: string;
  path: string;
}) {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: input.name,
    description: input.description,
    url: `${SITE_URL}${input.path}`,
    isPartOf: {
      "@type": "WebSite",
      name: "ZedApply",
      url: SITE_URL,
    },
  };
}

export function buildFaqJsonLd(
  faqs: ReadonlyArray<{ question: string; answer: string }>,
) {
  return {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: faqs.map((faq) => ({
      "@type": "Question",
      name: faq.question,
      acceptedAnswer: {
        "@type": "Answer",
        text: faq.answer,
      },
    })),
  };
}

/** Default FAQ content for location/industry hub pages. */
export function hubFaqContent(hubTitle: string): Array<{ question: string; answer: string }> {
  return [
    {
      question: `How do I find ${hubTitle.toLowerCase()}?`,
      answer:
        "ZedApply aggregates live job listings from employers, NGOs, and recruiters across Zambia. Browse the listings below or sign up free to get AI-matched roles sent to your WhatsApp.",
    },
    {
      question: "Is ZedApply free to use?",
      answer:
        "Yes. You can browse all jobs for free. Create a free account to upload your CV, get AI match scores, and receive WhatsApp job alerts.",
    },
    {
      question: "How often are listings updated?",
      answer:
        "Job listings refresh automatically throughout the day. New vacancies appear within minutes of being scraped or posted by employers.",
    },
  ];
}
