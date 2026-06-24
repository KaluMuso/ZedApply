import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import TendersPageClient from "./TendersPageClient";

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
        <div className="container mx-auto py-12 px-4">
          <div className="h-8 w-48 bg-muted animate-pulse rounded mb-6" />
          <div className="space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="h-32 bg-muted animate-pulse rounded-xl" />
            ))}
          </div>
        </div>
      }
    >
      <TendersPageClient />
    </Suspense>
  );
}
