"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  adminNotifications,
  type AdminNotificationCampaignSummary,
} from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const POLL_INTERVAL_MS = 5_000;
const ACTIVE_STATUSES = new Set(["pending", "sending"]);

function formatDelivery(c: AdminNotificationCampaignSummary): string {
  if (c.status === "scheduled") {
    return c.scheduled_at
      ? `Scheduled for ${new Date(c.scheduled_at).toLocaleString()}`
      : "Scheduled";
  }
  if (ACTIVE_STATUSES.has(c.status)) {
    return `Sending… ${c.recipients_queued} queued`;
  }
  const parts = [
    `Queued ${c.recipients_queued}`,
    `Sent ${c.recipients_sent}`,
    `Skipped ${c.recipients_skipped} (no push subscription)`,
  ];
  if (c.recipients_failed > 0) parts.push(`Failed ${c.recipients_failed}`);
  return parts.join(" · ");
}

export function CampaignHistory({
  token,
  watchCampaignId,
  onSettled,
}: {
  token: string;
  /** Campaign to poll until it leaves pending/sending. */
  watchCampaignId?: string | null;
  onSettled?: (campaign: AdminNotificationCampaignSummary) => void;
}) {
  const [campaigns, setCampaigns] = useState<
    AdminNotificationCampaignSummary[]
  >([]);
  const [error, setError] = useState<string | null>(null);
  const settledIds = useRef(new Set<string>());

  const load = useCallback(async () => {
    try {
      const data = await adminNotifications.listCampaigns(token, 10);
      setCampaigns(data.campaigns);
      setError(null);
      return data.campaigns;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load campaigns");
      return [];
    }
  }, [token]);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const tick = async () => {
      const rows = await load();
      if (cancelled) return;
      const watched = watchCampaignId
        ? rows.find((c) => c.id === watchCampaignId)
        : undefined;
      if (watched && !ACTIVE_STATUSES.has(watched.status)) {
        if (!settledIds.current.has(watched.id)) {
          settledIds.current.add(watched.id);
          onSettled?.(watched);
        }
        return;
      }
      if (watchCampaignId) {
        timer = setTimeout(() => void tick(), POLL_INTERVAL_MS);
      }
    };

    void tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [load, watchCampaignId, onSettled]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Recent campaigns</CardTitle>
      </CardHeader>
      <CardContent>
        {error ? (
          <p className="text-sm text-destructive">{error}</p>
        ) : campaigns.length === 0 ? (
          <p className="text-sm text-muted-foreground">No campaigns yet.</p>
        ) : (
          <ul className="space-y-3">
            {campaigns.map((c) => (
              <li
                key={c.id}
                className="rounded-lg border p-3 text-sm"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-medium">{c.title}</span>
                  <span className="shrink-0 text-xs uppercase tracking-wide text-muted-foreground">
                    {c.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {c.target_audience === "all"
                    ? "All users"
                    : `Tier: ${c.target_tier ?? "?"}`}
                  {" · "}
                  {new Date(c.created_at).toLocaleString()}
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {formatDelivery(c)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
