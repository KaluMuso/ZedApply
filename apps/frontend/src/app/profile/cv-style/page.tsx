import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import CvStylePageClient from "./CvStylePageClient";

export const metadata: Metadata = pageMetadata({
  title: "CV Style",
  path: "/profile/cv-style",
  description: "Select your CV template, customize style preferences, and upload a professional photo.",
});

export default function CvStylePage() {
  return (
    <Suspense fallback={null}>
      <CvStylePageClient />
    </Suspense>
  );
}
