import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import TendersPageClient from "./TendersPageClient";
import { TenderListSkeleton } from "./TenderListSkeleton";

export const metadata: Metadata = pageMetadata({
  title: "Tenders",
  path: "/tenders",
  description:
    "Procurement opportunities across Zambia — government, NGO, and private-sector tenders with verification badges and posting metadata.",
});

// Filters live in search params; rendering depends on auth-derived
// state. Static prerender would just bloat CI without giving any
// real-world benefit.
export const dynamic = "force-dynamic";

export default function TendersPage() {
  return (
    <Suspense
      fallback={
        <div className="container mx-auto max-w-6xl py-12 px-4">
          <div className="h-10 w-64 bg-muted animate-pulse rounded mb-2" />
          <div className="h-5 w-96 max-w-full bg-muted animate-pulse rounded mb-8" />
          <TenderListSkeleton count={5} />
        </div>
      }
    >
      <TendersPageClient />
    </Suspense>
  );
}
