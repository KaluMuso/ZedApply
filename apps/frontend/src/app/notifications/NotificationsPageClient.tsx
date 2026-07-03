"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import {
  notifications as notificationsApi,
  type InAppNotification,
} from "@/lib/api";
import { Icon } from "@/components/ui/Icon";
import { cn } from "@/lib/utils";
import {
  dayLabel,
  groupByDay,
  notificationHref,
  TYPE_META,
} from "./notification-helpers";

const PAGE_SIZE = 20;

function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString("en-ZM", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function NotificationsPageClient() {
  const router = useRouter();
  const { token, isAuthenticated, isLoading: authLoading } = useAuth();
  const [items, setItems] = useState<InAppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated || !token) {
      router.push("/auth?next=/notifications");
      return;
    }
    let cancelled = false;
    notificationsApi
      .list(token, PAGE_SIZE)
      .then((data) => {
        if (cancelled) return;
        setItems(data.items);
        setUnreadCount(data.unread_count);
        setHasMore(data.items.length === PAGE_SIZE);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [authLoading, isAuthenticated, token, router]);

  const loadMore = useCallback(async () => {
    if (!token || loadingMore) return;
    setLoadingMore(true);
    try {
      const data = await notificationsApi.list(token, PAGE_SIZE, items.length);
      setItems((prev) => {
        const seen = new Set(prev.map((item) => item.id));
        return [...prev, ...data.items.filter((item) => !seen.has(item.id))];
      });
      setUnreadCount(data.unread_count);
      setHasMore(data.items.length === PAGE_SIZE);
    } catch {
      /* keep current list */
    } finally {
      setLoadingMore(false);
    }
  }, [token, loadingMore, items.length]);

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
        /* optimistic; next fetch reconciles */
      }
    },
    [token],
  );

  const markAllRead = useCallback(async () => {
    if (!token || unreadCount === 0) return;
    const now = new Date().toISOString();
    setItems((prev) =>
      prev.map((item) => (item.read_at ? item : { ...item, read_at: now })),
    );
    setUnreadCount(0);
    try {
      await notificationsApi.markAllRead(token);
    } catch {
      /* optimistic; next fetch reconciles */
    }
  }, [token, unreadCount]);

  if (authLoading || (!isAuthenticated && !token)) return null;

  const groups = groupByDay(items);

  return (
    <main className="mx-auto max-w-2xl px-4 py-8">
      <div className="flex items-center justify-between gap-3 mb-6">
        <div>
          <h1 className="text-xl font-semibold">Notifications</h1>
          {unreadCount > 0 ? (
            <p className="text-sm text-muted-foreground mt-0.5">
              {unreadCount} unread
            </p>
          ) : null}
        </div>
        <div className="flex items-center gap-3">
          {unreadCount > 0 ? (
            <button
              type="button"
              onClick={() => void markAllRead()}
              className="text-sm font-medium text-muted-foreground hover:underline"
            >
              Mark all read
            </button>
          ) : null}
          <Link
            href="/settings/notifications"
            className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:underline"
          >
            <Icon name="settings" size={15} />
            Preferences
          </Link>
        </div>
      </div>

      {loading ? (
        <p className="py-12 text-center text-sm text-muted-foreground">
          Loading notifications…
        </p>
      ) : error ? (
        <p className="py-12 text-center text-sm text-muted-foreground">
          Could not load notifications. Please try again later.
        </p>
      ) : items.length === 0 ? (
        <div className="py-16 text-center">
          <Icon name="bell" size={32} className="mx-auto text-muted-foreground" />
          <p className="mt-4 text-sm font-medium">No notifications yet</p>
          <p className="mt-1 text-sm text-muted-foreground">
            Match alerts, deadline reminders, and announcements will show up
            here.
          </p>
          <Link
            href="/matches"
            className="mt-4 inline-block text-sm font-medium text-muted-foreground hover:underline"
          >
            Browse your matches
          </Link>
        </div>
      ) : (
        <>
          {groups.map((group) => (
            <section key={group.key} className="mb-6">
              <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                {dayLabel(group.key)}
              </h2>
              <div className="rounded-xl border bg-card overflow-hidden">
                {group.items.map((item) => {
                  const meta = TYPE_META[item.type] ?? TYPE_META.admin_broadcast;
                  const title =
                    typeof item.payload?.title === "string"
                      ? item.payload.title
                      : meta.label;
                  const body =
                    typeof item.payload?.body === "string"
                      ? item.payload.body
                      : "";
                  const unread = !item.read_at;
                  return (
                    <Link
                      key={item.id}
                      href={notificationHref(item)}
                      onClick={() => void markRead(item)}
                      className={cn(
                        "flex items-start gap-3 px-4 py-3 border-b last:border-b-0 hover:bg-muted/50",
                        unread && "bg-muted/30",
                      )}
                    >
                      <span className="mt-0.5 text-muted-foreground">
                        <Icon name={meta.icon} size={18} />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2">
                          <span
                            className={cn(
                              "text-sm leading-snug",
                              unread ? "font-semibold" : "font-medium",
                            )}
                          >
                            {title}
                          </span>
                          {unread ? (
                            <span
                              className="h-2 w-2 shrink-0 rounded-full bg-rose-600"
                              aria-label="Unread"
                            />
                          ) : null}
                        </span>
                        {body ? (
                          <span className="mt-0.5 block text-xs text-muted-foreground line-clamp-2">
                            {body}
                          </span>
                        ) : null}
                        <span className="mt-1 block text-[10px] text-muted-foreground">
                          {meta.label} · {formatTime(item.created_at)}
                        </span>
                      </span>
                    </Link>
                  );
                })}
              </div>
            </section>
          ))}
          {hasMore ? (
            <div className="text-center">
              <button
                type="button"
                onClick={() => void loadMore()}
                disabled={loadingMore}
                className="rounded-md border px-4 py-2 text-sm font-medium hover:bg-muted disabled:opacity-50"
              >
                {loadingMore ? "Loading…" : "Load more"}
              </button>
            </div>
          ) : null}
        </>
      )}
    </main>
  );
}
