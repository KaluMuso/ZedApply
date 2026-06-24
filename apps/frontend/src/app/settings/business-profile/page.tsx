import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site-metadata";
import BusinessProfilePageClient from "./BusinessProfilePageClient";

export const metadata: Metadata = pageMetadata({
  title: "Business profile",
  path: "/settings/business-profile",
  description:
    "Set up your business profile to receive AI-matched tender opportunities tailored to your industry, provinces, and capabilities.",
});

export default function BusinessProfilePage() {
  return <BusinessProfilePageClient />;
}
