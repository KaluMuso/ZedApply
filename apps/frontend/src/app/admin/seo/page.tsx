import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site-metadata";
import { AdminSeoPageClient } from "./AdminSeoPageClient";

export const metadata: Metadata = pageMetadata({
  title: "SEO monitoring",
  path: "/admin/seo",
  description: "Google Search Console indexation monitoring for Zed Apply.",
});

export default function AdminSeoPage() {
  return <AdminSeoPageClient />;
}
