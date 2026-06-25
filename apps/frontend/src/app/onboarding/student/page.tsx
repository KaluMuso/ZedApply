import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import { StudentOnboardingClient } from "./StudentOnboardingClient";

export const metadata: Metadata = {
  ...pageMetadata({
    title: "Student onboarding",
    path: "/onboarding/student",
    description: "Tell us if you are a student to unlock internship-focused matching on ZedApply.",
  }),
  robots: { index: false, follow: false },
};

export default function StudentOnboardingPage() {
  return (
    <main className="max-w-[1280px] mx-auto px-6 py-10 md:py-14">
      <Suspense fallback={<p className="text-sm text-muted-foreground">LoadingΓÇª</p>}>
        <StudentOnboardingClient />
      </Suspense>
    </main>
  );
}