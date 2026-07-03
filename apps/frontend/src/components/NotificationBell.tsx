"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { notifications as notificationsApi, type InAppNotification } from "@/lib/api";
import { Icon } from "@/components/ui/Icon";
import { cn } from "@/lib/utils";

const POLL_MS = 60_000;

function formatWhen(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("en-ZM", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function NotificationBell({ className }: { className?: string }) {
  const { token, isAuthenticated } = useAuth();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<InAppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const data = await notificationsApi.list(token, 20);
      setItems(data.items);
      setUnreadCount(data.unread_count);
    } catch {
      /* inbox is non-critical */
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!isAuthenticated || !token) return;
    void refresh();
    const id = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(id);
  }, [isAuthenticated, token, refresh]);

  const markRead = useCallback(
    async (notification: InAppNotification) => {
      if (!token || notification.read_at) return;
      try {
        await notificationsApi.markRead(token, notification.id);
        setItems((prev) =>
          prev.map((item) =>
            item.id === notification.id
              ? { ...item, read_at: new Date().toISOString() }
              : item,
          ),
        );
        setUnreadCount((count) => Math.max(0, count - 1));
      } catch {
        /* ignore */
      }
    },
    [token],
  );

  if (!isAuthenticated) return null;

  return (
    <div className={cn("relative", className)}>
      <button
        type="button"
        aria-label="Notifications"
        aria-expanded={open}
        className="relative inline-flex h-9 w-9 items-center justify-center rounded-md hover:bg-muted"
        onClick={() => {
          setOpen((value) => !value);
          void refresh();
        }}
      >
        <Icon name="bell" size={18} />
        {unreadCount > 0 ? (
          <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-600 text-white text-[10px] font-semibold flex items-center justify-center">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <>
          <button
            type="button"
            className="fixed inset-0 z-40 cursor-default"
            aria-label="Close notifications"
            onClick={() => setOpen(false)}
          />
          <div className="absolute right-0 z-50 mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-xl border bg-card shadow-lg overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b">
              <span className="text-sm font-semibold">Notifications</span>
              <span className="flex items-center gap-3">
                <Link
                  href="/notifications"
                  className="text-xs text-muted-foreground hover:underline"
                  onClick={() => setOpen(false)}
                >
                  View all
                </Link>
                <Link
                  href="/settings/notifications"
                  className="text-xs text-muted-foreground hover:underline"
                  onClick={() => setOpen(false)}
                >
                  Preferences
                </Link>
              </span>
            </div>
            <div className="max-h-80 overflow-y-auto">
              {loading && items.length === 0 ? (
                <p className="px-4 py-6 text-sm text-muted-foreground">Loading…</p>
              ) : items.length === 0 ? (
                <p className="px-4 py-6 text-sm text-muted-foreground">
                  No notifications yet.
                </p>
              ) : (
                items.map((item) => {
                  const title =
                    typeof item.payload?.title === "string"
                      ? item.payload.title
                      : "Notification";
                  const body =
                    typeof item.payload?.body === "string" ? item.payload.body : "";
                  const href =
                    typeof item.payload?.url === "string" ? item.payload.url : "/dashboard";
                  const unread = !item.read_at;
                  return (
                    <Link
                      key={item.id}
                      href={href}
                      className={cn(
                        "block px-4 py-3 border-b last:border-b-0 hover:bg-muted/50",
                        unread && "bg-muted/30",
                      )}
                      onClick={() => {
                        void markRead(item);
                        setOpen(false);
                      }}
                    >
                      <div className="text-sm font-medium leading-snug">{title}</div>
                      {body ? (
                        <div className="text-xs text-muted-foreground mt-0.5 line-clamp-2">
                          {body}
                        </div>
                      ) : null}
                      <div className="text-[10px] text-muted-foreground mt-1">
                        {formatWhen(item.created_at)}
                      </div>
                    </Link>
                  );
                })
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
