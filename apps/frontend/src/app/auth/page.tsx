import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import AuthPageClient from "./AuthPageClient";

export const metadata: Metadata = pageMetadata({
  title: "Sign In",
  path: "/auth",
  description:
    "Sign in to Zed Apply with your Zambian phone number — WhatsApp or email OTP, no password.",
});

// Server entry — exports metadata so the browser tab reads
// "Sign in — ZedApply" per the root layout's title template. The
// interactive form lives in AuthPageClient. Suspense is required
// because AuthPageClient calls `useSearchParams()` (Next 14 enforces
// a Suspense boundary around any Client Component that reads it).
export default function AuthPage() {
  return (
    <Suspense fallback={null}>
      <AuthPageClient />
    </Suspense>
  );
}
