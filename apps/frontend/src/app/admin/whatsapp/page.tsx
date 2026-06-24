"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { adminWhatsApp, type AdminWhatsAppDashboard } from "@/lib/api";
import { notify } from "@/lib/toast";
import { AdminTabLoader } from "../_components/AdminTabLoader";

const WhatsAppTab = dynamic(
  () => import("../_tabs/WhatsAppTab").then((m) => ({ default: m.WhatsAppTab })),
  { loading: () => <AdminTabLoader /> }
);

export default function AdminWhatsAppPage() {
  const { token } = useAuth();
  const [data, setData] = useState<AdminWhatsAppDashboard | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      setData(await adminWhatsApp.dashboard(token));
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Failed to load WhatsApp stats");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!token) return null;
  if (loading && !data) return <AdminTabLoader />;

  return (
    <WhatsAppTab
      token={token}
      data={data}
      onRefresh={load}
      onDrain={async () => {
        if (!token) return;
        const result = await adminWhatsApp.drainQueue(token);
        notify.success(
          `Drained queue: ${result.sent} sent, ${result.retry_scheduled} retry, ${result.dead_letter} dead`
        );
        await load();
      }}
      onHealthCheck={async () => {
        if (!token) return;
        const result = await adminWhatsApp.healthCheck(token);
        notify.info(
          result.is_healthy ? "WAHA session is healthy" : `WAHA unhealthy: ${result.session_status ?? "unknown"}`
        );
        await load();
      }}
    />
  );
}
