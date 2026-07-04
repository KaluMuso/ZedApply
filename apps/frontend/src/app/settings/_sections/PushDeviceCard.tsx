"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/lib/auth";
import {
  requestPushPermissionAndSubscribe,
  subscribeToWebPush,
} from "@/lib/pushNotifications";
import { notify } from "@/lib/toast";
import { SettingsCard } from "../_components/SettingsShell";

type PushState = "loading" | "unsupported" | "blocked" | "enabled" | "off";

const STATE_COPY: Record<Exclude<PushState, "loading">, string> = {
  unsupported: "This browser does not support push notifications.",
  blocked:
    "Notifications are blocked for this site. Allow them in your browser's site settings, then try again.",
  enabled: "Push alerts are on for this device.",
  off: "Get a browser notification when a new job scores 85%+ against your CV.",
};

export function PushDeviceCard() {
  const { token } = useAuth();
  const [state, setState] = useState<PushState>("loading");
  const [busy, setBusy] = useState(false);

  const detect = useCallback(async () => {
    if (
      typeof window === "undefined" ||
      !("Notification" in window) ||
      !("serviceWorker" in navigator)
    ) {
      setState("unsupported");
      return;
    }
    if (Notification.permission === "denied") {
      setState("blocked");
      return;
    }
    if (Notification.permission === "granted") {
      try {
        // getRegistration resolves immediately (unlike .ready, which hangs
        // when no service worker is registered).
        const registration = await navigator.serviceWorker.getRegistration();
        const subscription = await registration?.pushManager.getSubscription();
        setState(subscription ? "enabled" : "off");
      } catch {
        setState("off");
      }
      return;
    }
    setState("off");
  }, []);

  useEffect(() => {
    void detect();
  }, [detect]);

  const handleEnable = useCallback(async () => {
    if (!token || busy) return;
    setBusy(true);
    try {
      if (Notification.permission === "granted") {
        await subscribeToWebPush(token);
        setState("enabled");
        notify.custom.success("Push alerts enabled on this device.");
      } else {
        const result = await requestPushPermissionAndSubscribe(token);
        if (result === "granted") {
          setState("enabled");
          notify.custom.success("Push alerts enabled on this device.");
        } else if (result === "denied") {
          await detect();
          notify.error(
            "Notifications were not allowed. You can enable them from your browser's site settings.",
          );
        } else {
          setState("unsupported");
        }
      }
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Couldn't enable push alerts.");
    } finally {
      setBusy(false);
    }
  }, [token, busy, detect]);

  return (
    <SettingsCard className="mb-4">
      <div className="eyebrow mb-2">Browser push</div>
      <h3 className="font-medium text-sm mb-1">Instant match alerts on this device</h3>
      {state === "loading" ? (
        <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
      ) : (
        <>
          <p className="text-xs mb-3" style={{ color: "var(--muted)" }}>
            {STATE_COPY[state]}
          </p>
          {state === "off" ? (
            <button
              type="button"
              className="rounded-md bg-[var(--primary)] px-3 py-1.5 text-sm font-medium text-[var(--primary-foreground)] disabled:opacity-60"
              onClick={() => void handleEnable()}
              disabled={busy}
            >
              {busy ? "Enabling…" : "Enable on this device"}
            </button>
          ) : null}
          {state === "enabled" ? (
            <p className="text-xs" style={{ color: "var(--muted)" }}>
              To turn alerts off, block notifications for this site in your
              browser settings.
            </p>
          ) : null}
        </>
      )}
    </SettingsCard>
  );
}
