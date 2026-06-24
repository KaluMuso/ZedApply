import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import TendersMatchesPageClient from "./TendersMatchesPageClient";

export const metadata: Metadata = pageMetadata({
  title: "My Tender Matches",
  path: "/tenders/matches",
  description:
    "AI-matched procurement opportunities tailored to your business profile.",
});

export const dynamic = "force-dynamic";

export default function TendersMatchesPage() {
  return (
    <Suspense fallback={null}>
      <TendersMatchesPageClient />
    </Suspense>
  );
}
