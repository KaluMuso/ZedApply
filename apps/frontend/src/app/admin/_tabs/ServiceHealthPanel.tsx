"use client";

import { useEffect, useState } from "react";
import type { AdminAutomationStatus, AdminServicesHealth } from "@/lib/api";
import { admin } from "@/lib/api";
import { Pill } from "@/components/ui/pill";

const SERVICE_TILES: {
  key: keyof AdminServicesHealth;
  label: string;
  hint: string;
}[] = [
  { key: "n8n", label: "n8n", hint: "Workflow scheduler" },
  { key: "waha", label: "WAHA", hint: "WhatsApp gateway" },
  { key: "supabase", label: "Supabase", hint: "Database" },
];

/**
 * "Service health" row on the admin Overview tab: three small tiles
 * (n8n / WAHA / Supabase) fed by GET /admin/automation/status `services`.
 * State is conveyed by the Healthy/Unreachable pill text, not colour alone.
 */
export function ServiceHealthPanel({ token }: { token: string }) {
  const [status, setStatus] = useState<AdminAutomationStatus | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    admin
      .automationStatus(token)
      .then(setStatus)
      .catch(() => setFailed(true));
  }, [token]);

  return (
    <div className="mt-4 rounded-lg border bg-card p-4">
      <p className="font-medium">Service health</p>
      <p className="text-xs text-muted-foreground">
        Live reachability of the automation stack (checked on load)
      </p>
      {failed ? (
        <p className="mt-3 text-sm text-muted-foreground" role="status">
          Could not load service health.
        </p>
      ) : !status ? (
        <p className="mt-3 text-sm text-muted-foreground" role="status">
          Checking services…
        </p>
      ) : (
        <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-3">
          {SERVICE_TILES.map(({ key, label, hint }) => {
            const check = status.services?.[key];
            const ok = check?.ok === true;
            return (
              <div key={key} className="rounded-lg border p-3" data-testid={`service-tile-${key}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">{label}</span>
                  <Pill variant={ok ? "success" : "danger"}>
                    {ok ? "Healthy" : "Unreachable"}
                  </Pill>
                </div>
                <p className="mt-1 text-xs text-muted-foreground tabular-nums">
                  {check?.latency_ms != null
                    ? `${hint} · ${check.latency_ms} ms`
                    : check?.error
                      ? `${hint} · ${check.error}`
                      : hint}
                </p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
