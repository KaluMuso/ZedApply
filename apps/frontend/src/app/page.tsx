import type { Metadata } from "next";
import { HomeStructuredData } from "@/components/marketing/HomeStructuredData";
import {
  SITE_DEFAULT_DESCRIPTION,
  SITE_DEFAULT_TITLE,
  SITE_OG_DESCRIPTION,
  SITE_OG_IMAGE_PATH,
  SITE_URL,
} from "@/lib/site-metadata";
import HomePageClient, { type HomeFaqItem, type HomeTierItem } from "./HomePageClient";
import { fetchBuildSafeJson } from "@/lib/fetch-build-safe";

export const metadata: Metadata = {
  title: { absolute: SITE_DEFAULT_TITLE },
  description: SITE_DEFAULT_DESCRIPTION,
  alternates: { canonical: SITE_URL },
  openGraph: {
    title: SITE_DEFAULT_TITLE,
    description: SITE_OG_DESCRIPTION,
    url: SITE_URL,
    type: "website",
    images: [{ url: SITE_OG_IMAGE_PATH, width: 1200, height: 630, alt: SITE_DEFAULT_TITLE }],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_DEFAULT_TITLE,
    description: SITE_OG_DESCRIPTION,
    images: [SITE_OG_IMAGE_PATH],
  },
};

import { Suspense } from "react";
import { Loader2 } from "lucide-react";

async function DynamicHomeContent() {
  const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

  const [faqsBody, tiersBody] = await Promise.all([
    fetchBuildSafeJson<{ faqs?: HomeFaqItem[] }>(`${API_URL}/faqs`),
    fetchBuildSafeJson<{ tiers?: HomeTierItem[] }>(`${API_URL}/tiers`),
  ]);

  const faqsData = faqsBody?.faqs ?? [];
  const tiersData = tiersBody?.tiers ?? [];

  return <HomePageClient initialFaqs={faqsData} initialTiers={tiersData} />;
}

export default function HomePage() {
  return (
    <>
      <HomeStructuredData />
      <Suspense
        fallback={
          <div
            className="flex min-h-screen items-center justify-center"
            role="status"
            aria-label="Loading"
          >
            <Loader2 className="size-8 animate-spin text-primary-500" aria-hidden />
          </div>
        }
      >
        <DynamicHomeContent />
      </Suspense>
    </>
  );
}
