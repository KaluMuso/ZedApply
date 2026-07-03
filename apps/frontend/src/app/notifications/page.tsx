import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site-metadata";
import { NotificationsPageClient } from "./NotificationsPageClient";

export const metadata: Metadata = pageMetadata({
  title: "Notifications",
  path: "/notifications",
  description: "All the match alerts, reminders, and updates you have received on Zed Apply.",
});

export default function NotificationsPage() {
  return <NotificationsPageClient />;
}
