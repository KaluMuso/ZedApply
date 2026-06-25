import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import InternshipsPageClient from "./InternshipsPageClient";

export const metadata: Metadata = pageMetadata({
  title: "Internships in Zambia",
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { getSeoOpportunity } from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../jobs/JobsPageClient";

export const revalidate = 1800;

const hub = getSeoOpportunity("internships");

export const metadata: Metadata = pageMetadata({
  title: hub?.title ?? "Internships in Zambia",
  description:
    hub?.description ??
    "Internships and attachments for students and recent graduates across Zambia.",
  path: "/internships",
  description:
    "Internship and early-career roles across Zambia — filter by location, upload your CV, and get AI matches on WhatsApp.",
});

export const dynamic = "force-dynamic";

export default function InternshipsPage() {
  const internshipsHub = getSeoOpportunity("internships");
  if (!internshipsHub) {
    return (
      <Suspense fallback={null}>
        <JobsPageClient initialEmploymentType="internship" />
      </Suspense>
    );
  }

  return (
    <Suspense
      fallback={
        <div className="container mx-auto py-12 px-4">
          <div className="h-8 w-56 bg-muted animate-pulse rounded mb-6" />
          <div className="space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="h-32 bg-muted animate-pulse rounded-xl" />
            ))}
          </div>
        </div>
      }
    >
      <InternshipsPageClient />
    </Suspense>
    <SeoHubShell hub={internshipsHub}>
      <Suspense fallback={null}>
        <JobsPageClient initialEmploymentType="internship" initialSort="recent" />
      </Suspense>
    </SeoHubShell>
  );
}
