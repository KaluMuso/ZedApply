import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import CompanyDetailClient from "./CompanyDetailClient";

export const metadata: Metadata = pageMetadata({
  title: "Company profile",
  description: "Employer profile: industry, footprint, summary, and social links.",
});

export const dynamic = "force-dynamic";

export default function CompanyDetailPage({
  params,
}: {
  params: { slug: string };
}) {
  return (
    <Suspense fallback={null}>
      <CompanyDetailClient slug={params.slug} />
    </Suspense>
  );
}
