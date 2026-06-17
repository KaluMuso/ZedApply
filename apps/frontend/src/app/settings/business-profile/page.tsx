import type { Metadata } from "next";
import BusinessProfilePageClient from "./BusinessProfilePageClient";

export const metadata: Metadata = {
  title: "Business profile · ZedApply",
  description:
    "Set up your business profile to receive AI-matched tender opportunities tailored to your industry, provinces, and capabilities.",
};

export default function BusinessProfilePage() {
  return <BusinessProfilePageClient />;
}
