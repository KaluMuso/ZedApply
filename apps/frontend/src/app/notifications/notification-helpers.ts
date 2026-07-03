import type {
  InAppNotification,
  InAppNotificationType,
} from "@/lib/api";

export const TYPE_META: Record<
  InAppNotificationType,
  { icon: string; label: string }
> = {
  web_push: { icon: "sparkle", label: "Match alert" },
  tier_expiry: { icon: "clock", label: "Subscription" },
  invoice: { icon: "file", label: "Billing" },
  admin_broadcast: { icon: "bell", label: "Announcement" },
};

/** Resolve the in-app destination for a notification, internal paths only. */
export function notificationHref(notification: InAppNotification): string {
  const url = notification.payload?.url;
  if (typeof url === "string" && url.startsWith("/") && !url.startsWith("//")) {
    return url;
  }
  const matchId = notification.payload?.match_id;
  if (notification.type === "web_push" && typeof matchId === "string") {
    return `/matches/${encodeURIComponent(matchId)}`;
  }
  return "/dashboard";
}

/** Local-date key like "2026-07-03" for grouping. */
function dayKey(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "unknown";
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function dayLabel(key: string): string {
  if (key === "unknown") return "Earlier";
  const today = dayKey(new Date().toISOString());
  const yesterday = dayKey(
    new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString(),
  );
  if (key === today) return "Today";
  if (key === yesterday) return "Yesterday";
  const [y, m, d] = key.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-ZM", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: y === new Date().getFullYear() ? undefined : "numeric",
  });
}

export interface NotificationDayGroup {
  key: string;
  items: InAppNotification[];
}

/** Group notifications by local day, preserving newest-first order. */
export function groupByDay(
  items: InAppNotification[],
): NotificationDayGroup[] {
  const groups: NotificationDayGroup[] = [];
  for (const item of items) {
    const key = dayKey(item.created_at);
    const last = groups[groups.length - 1];
    if (last && last.key === key) {
      last.items.push(item);
    } else {
      groups.push({ key, items: [item] });
    }
  }
  return groups;
}
