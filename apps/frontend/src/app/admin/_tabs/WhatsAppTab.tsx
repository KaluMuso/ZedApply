"use client";

import type { AdminWhatsAppDashboard } from "@/lib/api";

type Props = {
  token: string;
  data: AdminWhatsAppDashboard | null;
  onRefresh: () => Promise<void>;
  onDrain: () => Promise<void>;
  onHealthCheck: () => Promise<void>;
};

function StatCard({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4 shadow-sm">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint ? <p className="mt-1 text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

export function WhatsAppTab({ data, onRefresh, onDrain, onHealthCheck }: Props) {
  const health = data?.waha_health;
  const healthy = health?.is_healthy ?? false;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">WhatsApp Reliability</h1>
          <p className="text-sm text-muted-foreground">
            Central queue, delivery receipts, and WAHA session health
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void onRefresh()}
            className="rounded-lg border border-border px-3 py-2 text-sm hover:bg-muted"
          >
            Refresh
          </button>
          <button
            type="button"
            onClick={() => void onDrain()}
            className="rounded-lg bg-primary px-3 py-2 text-sm text-primary-foreground"
          >
            Drain queue
          </button>
          <button
            type="button"
            onClick={() => void onHealthCheck()}
            className="rounded-lg border border-border px-3 py-2 text-sm hover:bg-muted"
          >
            Check WAHA
          </button>
        </div>
      </div>

      <div
        className={`rounded-xl border p-4 ${
          healthy ? "border-emerald-500/40 bg-emerald-500/5" : "border-amber-500/40 bg-amber-500/5"
        }`}
      >
        <p className="font-medium">{healthy ? "WAHA session healthy" : "WAHA session needs attention"}</p>
        <p className="text-sm text-muted-foreground">
          Status: {health?.session_status ?? "unknown"}
          {health?.checked_at ? ` · last check ${new Date(health.checked_at).toLocaleString()}` : ""}
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Sent today" value={data?.sent_today ?? 0} />
        <StatCard
          label="Delivery rate"
          value={data?.delivery_rate_pct != null ? `${data.delivery_rate_pct}%` : "—"}
          hint="From receipt acks today"
        />
        <StatCard
          label="Failure rate"
          value={data?.failure_rate_pct != null ? `${data.failure_rate_pct}%` : "—"}
        />
        <StatCard label="Retry queue" value={data?.retry_queue_count ?? 0} hint={`${data?.pending_count ?? 0} pending`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-border bg-card p-4">
          <h2 className="font-medium">Dead letters ({data?.dead_letter_count ?? 0})</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {(data?.recent_dead_letters ?? []).length === 0 ? (
              <li className="text-muted-foreground">No recent dead letters</li>
            ) : (
              data?.recent_dead_letters.map((row) => (
                <li key={row.id} className="rounded-lg bg-muted/50 p-2">
                  <p className="font-medium">{row.message_type}</p>
                  <p className="text-xs text-muted-foreground">{row.destination}</p>
                  <p className="text-xs">{row.last_error}</p>
                </li>
              ))
            )}
          </ul>
        </section>

        <section className="rounded-xl border border-border bg-card p-4">
          <h2 className="font-medium">Retry queue</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {(data?.recent_retry_queue ?? []).length === 0 ? (
              <li className="text-muted-foreground">Queue is clear</li>
            ) : (
              data?.recent_retry_queue.map((row) => (
                <li key={row.id} className="rounded-lg bg-muted/50 p-2">
                  <p className="font-medium">
                    {row.message_type} · attempt {row.attempt_count}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Next: {new Date(row.next_attempt_at).toLocaleString()}
                  </p>
                  {row.last_error ? <p className="text-xs">{row.last_error}</p> : null}
                </li>
              ))
            )}
          </ul>
        </section>
      </div>
    </div>
  );
}
