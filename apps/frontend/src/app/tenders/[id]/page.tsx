import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import TenderDetailClient from "./TenderDetailClient";

export const metadata: Metadata = pageMetadata({
  title: "Tender details",
  description: "Full tender posting with deadlines, requirements, and verification status.",
});

export const dynamic = "force-dynamic";

export default function TenderDetailPage({ params }: { params: { id: string } }) {
  return (
    <Suspense fallback={null}>
      <TenderDetailClient tenderId={params.id} />
    </Suspense>
  );
}
