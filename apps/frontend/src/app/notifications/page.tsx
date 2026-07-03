import type { Metadata } from "next";
import { Suspense } from "react";
import { pageMetadata } from "@/lib/site-metadata";
import NotificationsPageClient from "./NotificationsPageClient";

export const metadata: Metadata = pageMetadata({
  title: "Notifications",
  path: "/notifications",
  description:
    "Match alerts, deadline reminders, and announcements on Zed Apply.",
});

export default function NotificationsPage() {
  return (
    <Suspense fallback={null}>
      <NotificationsPageClient />
    </Suspense>
  );
}
