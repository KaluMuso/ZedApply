/**
 * Shared tone helpers for the tender authenticity badge and the
 * closing-countdown chip.
 *
 * TenderCard and TenderDetailClient used to hand-roll the same
 * span + colour-ramp markup; this module is the single source of
 * truth, built on the ui Pill primitive. Thresholds and copy match
 * the original TenderCard implementation exactly: danger when the
 * tender is closed or closes today, warning within 7 days, muted
 * otherwise.
 */

"use client";

import { CalendarDays, ShieldAlert, ShieldCheck } from "lucide-react";
import { Pill } from "@/components/ui/pill";
import { cn } from "@/lib/utils";
import { useMounted } from "@/hooks/useMounted";
import { type TenderAuthenticityStatus, daysUntil } from "@/lib/tenders-api";

export interface AuthenticityBadgeSpec {
  label: string;
  variant: "success" | "warning" | "muted";
  Icon: typeof ShieldCheck;
}

export function authenticityBadgeSpec(
  status: TenderAuthenticityStatus,
): AuthenticityBadgeSpec | null {
  switch (status) {
    case "verified":
      return { label: "Verified", variant: "success", Icon: ShieldCheck };
    case "unverified":
      return { label: "Unverified", variant: "warning", Icon: ShieldAlert };
    case "suspicious":
    case "fraudulent":
      // RLS hides these from non-admins, so this branch is admin-only.
      return { label: "Flagged", variant: "warning", Icon: ShieldAlert };
    default:
      return null;
  }
}

export interface ClosingCountdownSpec {
  label: string;
  variant: "danger" | "warning" | "muted";
}

/**
 * `format: "short"` keeps TenderCard's compact copy ("Closes in 5d");
 * `format: "long"` keeps TenderDetailClient's fuller wording
 * ("Closes in 5 days" / "Closed 2 days ago").
 */
export function closingCountdownSpec(
  closing: string | null | undefined,
  format: "short" | "long" = "short",
): ClosingCountdownSpec {
  const d = daysUntil(closing);
  if (d == null) {
    return {
      label: format === "short" ? "Closing date TBC" : "Date TBC",
      variant: "muted",
    };
  }
  if (d < 0) {
    return {
      label:
        format === "short"
          ? "Closed"
          : `Closed ${Math.abs(d)} day${d === -1 ? "" : "s"} ago`,
      variant: "danger",
    };
  }
  if (d === 0) return { label: "Closes today", variant: "danger" };
  return {
    label:
      format === "short"
        ? `Closes in ${d}d`
        : `Closes in ${d} day${d === 1 ? "" : "s"}`,
    variant: d <= 7 ? "warning" : "muted",
  };
}

export function AuthenticityBadge({
  status,
  className,
}: {
  status: TenderAuthenticityStatus;
  className?: string;
}) {
  const spec = authenticityBadgeSpec(status);
  if (!spec) return null;
  return (
    <Pill variant={spec.variant} className={cn("shrink-0", className)}>
      <spec.Icon className="h-3 w-3" aria-hidden />
      {spec.label}
    </Pill>
  );
}

export function ClosingCountdownPill({
  closingDate,
  format = "short",
  className,
}: {
  closingDate: string | null | undefined;
  format?: "short" | "long";
  className?: string;
}) {
  const mounted = useMounted();
  // Countdown depends on "now"; render it only after mount so SSR markup matches.
  if (!mounted) return null;
  const spec = closingCountdownSpec(closingDate, format);
  return (
    <Pill variant={spec.variant} className={cn("shrink-0 tabular-nums", className)}>
      <CalendarDays className="h-3 w-3" aria-hidden />
      {spec.label}
    </Pill>
  );
}
