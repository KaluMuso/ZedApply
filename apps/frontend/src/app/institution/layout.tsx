import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site-metadata";

export const metadata: Metadata = pageMetadata({
  title: "Institution",
  path: "/institution",
  description: "ZedApply training institution portal — cohort placement tracking.",
});

export default function InstitutionRootLayout({ children }: { children: React.ReactNode }) {
  return children;
}
