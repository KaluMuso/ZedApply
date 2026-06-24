import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import MatchesPageClient from "./MatchesPageClient";

export const metadata: Metadata = pageMetadata({
  title: "Matches",
  path: "/matches",
  description:
    "See AI-scored job matches tailored to your CV and skills on Zed Apply.",
});

export default function MatchesPage() {
  return (
    <Suspense fallback={null}>
      <MatchesPageClient />
    </Suspense>
  );
}
