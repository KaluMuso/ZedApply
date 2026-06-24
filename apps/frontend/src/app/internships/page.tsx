import type { Metadata } from "next";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../jobs/JobsPageClient";

export const revalidate = 60;

export const metadata: Metadata = pageMetadata({
  title: "Internships in Zambia",
  description:
    "Browse internship and attachment opportunities for students and graduates across Zambia on ZedApply.",
  path: "/internships",
});

export default function InternshipsPage() {
  return (
    <SeoHubShell
      title="Internships in Zambia"
      description="Internship and graduate attachment opportunities updated daily from live listings."
      path="/internships"
      breadcrumbs={[
        { name: "Home", path: "/" },
        { name: "Internships", path: "/internships" },
      ]}
    >
      <Suspense fallback={null}>
        <JobsPageClient initialEmploymentType="internship" initialSort="recent" />
      </Suspense>
    </SeoHubShell>
  );
}
