import { buildCanonicalUrl } from "@/lib/site-metadata";
import type { SeoBreadcrumbItem, SeoFaqItem } from "./types";

export function buildBreadcrumbJsonLd(items: SeoBreadcrumbItem[]) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: item.name,
      item: buildCanonicalUrl(item.path),
    })),
  };
}

export function buildFaqJsonLd(items: SeoFaqItem[]) {
  return {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: items.map((item) => ({
      "@type": "Question",
      name: item.question,
      acceptedAnswer: {
        "@type": "Answer",
        text: item.answer,
      },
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
    url: buildCanonicalUrl(input.path),
    isPartOf: {
      "@type": "WebSite",
      name: "ZedApply",
      url: buildCanonicalUrl("/"),
    },
  };
}

export function defaultHubFaqs(hubTitle: string): SeoFaqItem[] {
  return [
    {
      question: `How do I find ${hubTitle.toLowerCase()}?`,
      answer:
        "Browse live listings on this page, then create a free ZedApply account to get AI-matched roles and WhatsApp alerts when new vacancies match your CV.",
    },
    {
      question: "Is ZedApply free to use?",
      answer:
        "Yes. You can upload your CV, browse jobs, and receive a limited number of AI matches on the free tier. Paid plans unlock more matches and faster WhatsApp digests.",
    },
    {
      question: "How often are listings updated?",
      answer:
        "ZedApply aggregates jobs from employers, NGOs, and recruiters across Zambia. New postings appear throughout the day as they are ingested.",
    },
  ];
}
