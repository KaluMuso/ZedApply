import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import InternshipsPageClient from "./InternshipsPageClient";

export const metadata: Metadata = pageMetadata({
  title: "Internships in Zambia",
  path: "/internships",
  description:
    "Internship and early-career roles across Zambia ΓÇö filter by location, upload your CV, and get AI matches on WhatsApp.",
});

export const dynamic = "force-dynamic";

export default function InternshipsPage() {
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
  );
}