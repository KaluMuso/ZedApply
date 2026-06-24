import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import CompaniesPageClient from "./CompaniesPageClient";

export const metadata: Metadata = pageMetadata({
  title: "Employers",
  path: "/companies",
  description:
    "Browse 140+ companies hiring across Zambia — industry, headcount, footprint, and direct social links.",
});

export const dynamic = "force-dynamic";

export default function CompaniesPage() {
  return (
    <Suspense
      fallback={
        <div className="container mx-auto py-12 px-4">
          <div className="h-8 w-48 bg-muted animate-pulse rounded mb-6" />
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-40 bg-muted animate-pulse rounded-xl" />
            ))}
          </div>
        </div>
      }
    >
      <CompaniesPageClient />
    </Suspense>
  );
}
