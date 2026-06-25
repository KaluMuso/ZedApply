"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import {
  admin,
  type GscHealthResponse,
  type IndexationAuditResponse,
  type GscSnapshotResponse,
} from "@/lib/api";
import { notify } from "@/lib/toast";
import { btnClass } from "@/lib/cn-ui";

export function AdminSeoPageClient() {
  const { token } = useAuth();
  const [health, setHealth] = useState<GscHealthResponse | null>(null);
  const [audit, setAudit] = useState<IndexationAuditResponse | null>(null);
  const [snapshots, setSnapshots] = useState<GscSnapshotResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [capturing, setCapturing] = useState(false);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const [healthRes, auditRes, snapshotRes] = await Promise.all([
        admin.seo.gscHealth(token),
        admin.seo.indexationAudit(token),
        admin.seo.snapshots(token),
      ]);
      setHealth(healthRes);
      setAudit(auditRes);
      setSnapshots(snapshotRes.snapshots);
    } catch (error) {
      notify.error(error instanceof Error ? error.message : "Failed to load SEO monitoring");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  const captureSnapshot = async () => {
    if (!token) return;
    setCapturing(true);
    try {
      const snapshot = await admin.seo.captureSnapshot(token);
      notify.success("GSC snapshot saved");
      setSnapshots((prev) => [snapshot, ...prev].slice(0, 12));
    } catch (error) {
      notify.error(error instanceof Error ? error.message : "Snapshot failed");
    } finally {
      setCapturing(false);
    }
  };

  if (!token) return null;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground m-0">
          Google Search Console indexation monitoring — hub sitemap coverage, orphans, trends.
        </p>
        <button
          type="button"
          className={btnClass("secondary")}
          disabled={capturing || loading}
          onClick={() => void captureSnapshot()}
        >
          {capturing ? "Capturing…" : "Capture snapshot"}
        </button>
      </div>

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : (
        <>
          <section className="rounded-xl border p-4" style={{ borderColor: "var(--line)" }}>
            <h2 className="text-base font-semibold m-0">GSC connection</h2>
            {health ? (
              <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-muted-foreground">Status</dt>
                  <dd className="font-medium">{health.status}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Site</dt>
                  <dd className="font-mono text-xs">{health.site_url}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-muted-foreground">Message</dt>
                  <dd>{health.message}</dd>
                </div>
              </dl>
            ) : null}
          </section>

          {audit ? (
            <section className="rounded-xl border p-4" style={{ borderColor: "var(--line)" }}>
              <h2 className="text-base font-semibold m-0">Indexation audit</h2>
              <p className="text-xs text-muted-foreground mt-1">
                Audited {new Date(audit.audited_at).toLocaleString()}
              </p>
              <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
                <div>
                  <dt className="text-muted-foreground">Hub URLs in sitemap</dt>
                  <dd className="font-medium">{audit.sitemap_hub_count}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">28d impressions</dt>
                  <dd className="font-medium">{audit.impressions_total_28d ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Pages with impressions</dt>
                  <dd className="font-medium">{audit.pages_with_impressions ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Footer-linked hubs</dt>
                  <dd className="font-medium">{audit.footer_linked_count}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Not in footer nav</dt>
                  <dd className="font-medium">{audit.unlinked_hub_count}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Flagged orphans</dt>
                  <dd className="font-medium">{audit.orphans.length}</dd>
                </div>
              </dl>
              {audit.orphans.length > 0 ? (
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left text-muted-foreground">
                        <th className="py-1 pr-3">Path</th>
                        <th className="py-1 pr-3">Reason</th>
                        <th className="py-1">Impressions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {audit.orphans.slice(0, 25).map((orphan) => (
                        <tr key={`${orphan.path}-${orphan.reason}`}>
                          <td className="py-1 pr-3 font-mono">{orphan.path}</td>
                          <td className="py-1 pr-3">{orphan.reason}</td>
                          <td className="py-1">{orphan.impressions_28d ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
            </section>
          ) : null}

          {snapshots.length > 0 ? (
            <section className="rounded-xl border p-4" style={{ borderColor: "var(--line)" }}>
              <h2 className="text-base font-semibold m-0">Weekly snapshots</h2>
              <ul className="mt-3 space-y-2 text-sm">
                {snapshots.map((row) => (
                  <li key={row.id} className="flex flex-wrap gap-x-4 gap-y-1">
                    <span>{new Date(row.captured_at).toLocaleDateString()}</span>
                    <span>{row.impressions ?? 0} imp</span>
                    <span>{row.clicks ?? 0} clicks</span>
                    <span>{row.orphan_count} orphans</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}
