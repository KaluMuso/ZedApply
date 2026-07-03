"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  notifications as notificationsApi,
  type InAppNotification,
  type InAppNotificationType,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Icon } from "@/components/ui/Icon";
import { cn } from "@/lib/utils";

const PAGE_LIMIT = 100;

const TYPE_META: Record<InAppNotificationType, { label: string; icon: string }> = {
  match_digest: { label: "Match digest", icon: "sparkle" },
  auto_match: { label: "New match", icon: "sparkle" },
  system: { label: "Update", icon: "bell" },
  billing: { label: "Billing", icon: "file" },
};

function dayLabel(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Earlier";
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const day = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const diffDays = Math.round((today.getTime() - day.getTime()) / 86_400_000);
  if (diffDays <= 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  return date.toLocaleDateString("en-ZM", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

function timeLabel(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString("en-ZM", { hour: "2-digit", minute: "2-digit" });
}

export function NotificationsPageClient() {
  const router = useRouter();
  const { token, isAuthenticated, isLoading: authLoading } = useAuth();
  const [items, setItems] = useState<InAppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [markingAll, setMarkingAll] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.replace("/auth?next=/notifications");
    }
  }, [authLoading, isAuthenticated, router]);

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const data = await notificationsApi.list(token, PAGE_LIMIT);
      setItems(data.items);
      setUnreadCount(data.unread_count);
    } catch {
      setError("Could not load notifications. Pull to refresh or try again shortly.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (token) void refresh();
  }, [token, refresh]);

  const markRead = useCallback(
    async (notification: InAppNotification) => {
      if (!token || notification.read_at) return;
      setItems((prev) =>
        prev.map((item) =>
          item.id === notification.id
            ? { ...item, read_at: new Date().toISOString() }
            : item,
        ),
      );
      setUnreadCount((count) => Math.max(0, count - 1));
      try {
        await notificationsApi.markRead(token, notification.id);
      } catch {
        /* optimistic; the next refresh reconciles */
      }
    },
    [token],
  );

  const markAllRead = useCallback(async () => {
    if (!token || markingAll) return;
    const unread = items.filter((item) => !item.read_at);
    if (unread.length === 0) return;
    setMarkingAll(true);
    const now = new Date().toISOString();
    setItems((prev) => prev.map((item) => ({ ...item, read_at: item.read_at ?? now })));
    setUnreadCount(0);
    try {
      await Promise.allSettled(
        unread.map((item) => notificationsApi.markRead(token, item.id)),
      );
    } finally {
      setMarkingAll(false);
    }
  }, [token, markingAll, items]);

  const groups = useMemo(() => {
    const byDay = new Map<string, InAppNotification[]>();
    for (const item of items) {
      const key = dayLabel(item.created_at);
      const bucket = byDay.get(key);
      if (bucket) bucket.push(item);
      else byDay.set(key, [item]);
    }
    return Array.from(byDay.entries());
  }, [items]);

  if (authLoading || (!isAuthenticated && !token)) {
    return (
      <main className="mx-auto max-w-2xl px-4 py-10">
        <p className="text-sm text-muted-foreground">Loading…</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-2xl px-4 py-8">
      <div className="flex items-center justify-between gap-3 mb-6">
        <div>
          <p className="text-xs uppercase tracking-widest text-muted-foreground">
            Your inbox
          </p>
          <h1 className="text-2xl font-semibold">Notifications</h1>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void markAllRead()}
            disabled={markingAll || unreadCount === 0}
            className="text-xs rounded-md border px-3 py-1.5 hover:bg-muted disabled:opacity-50"
          >
            {markingAll ? "Marking…" : "Mark all read"}
          </button>
          <Link
            href="/settings/notifications"
            className="text-xs rounded-md border px-3 py-1.5 hover:bg-muted"
          >
            Preferences
          </Link>
        </div>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-300/40 bg-rose-500/10 px-4 py-3 text-sm mb-4">
          {error}{" "}
          <button type="button" className="underline" onClick={() => void refresh()}>
            Retry
          </button>
        </div>
      ) : null}

      {loading && items.length === 0 ? (
        <div className="space-y-2">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-16 rounded-lg bg-muted/40 animate-pulse" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border px-6 py-12 text-center">
          <Icon name="bell" size={28} className="mx-auto mb-3 text-muted-foreground" />
          <h2 className="text-base font-medium">No notifications yet</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Match alerts, closing-date reminders, and account updates will appear
            here as they arrive.
          </p>
          <Link
            href="/matches"
            className="inline-block mt-4 text-sm rounded-md border px-4 py-2 hover:bg-muted"
          >
            Go to your matches
          </Link>
        </div>
      ) : (
        groups.map(([day, dayItems]) => (
          <section key={day} className="mb-6">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
              {day}
            </h2>
            <div className="rounded-xl border divide-y overflow-hidden">
              {dayItems.map((item) => {
                const meta = TYPE_META[item.type] ?? TYPE_META.system;
                const title =
                  typeof item.payload?.title === "string"
                    ? item.payload.title
                    : meta.label;
                const body =
                  typeof item.payload?.body === "string" ? item.payload.body : "";
                const href =
                  typeof item.payload?.url === "string"
                    ? item.payload.url
                    : "/matches";
                const unread = !item.read_at;
                return (
                  <Link
                    key={item.id}
                    href={href}
                    onClick={() => void markRead(item)}
                    className={cn(
                      "flex items-start gap-3 px-4 py-3 hover:bg-muted/50",
                      unread && "bg-muted/30",
                    )}
                  >
                    <span className="mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border">
                      <Icon name={meta.icon} size={15} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-2">
                        <span className="text-sm font-medium leading-snug truncate">
                          {title}
                        </span>
                        {unread ? (
                          <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-500" />
                        ) : null}
                      </span>
                      {body ? (
                        <span className="block text-xs text-muted-foreground mt-0.5 line-clamp-2">
                          {body}
                        </span>
                      ) : null}
                      <span className="block text-[11px] text-muted-foreground mt-1">
                        {meta.label} · {timeLabel(item.created_at)}
                      </span>
                    </span>
                  </Link>
                );
              })}
            </div>
          </section>
        ))
      )}
    </main>
  );
}
