import type { Subscription } from "@/lib/api";

export const TIER_LABELS: Record<string, string> = {
  free: "Free",
  starter: "Starter (K125/mo)",
  professional: "Professional (K250/mo)",
  super_standard: "Super Standard (K500/mo)",
};

export interface PlanDisplay {
  /** Text for the tier badge / plan card heading. */
  label: string;
  /** True when a paid plan has lapsed (subscription.active === false). */
  expired: boolean;
  /** Show a "Renew" link to billing. */
  showRenew: boolean;
}

function formatDate(iso: string): string | null {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/**
 * Resolve what the profile header / plan card should show. `active` comes
 * from GET /subscription; when it is explicitly false on a paid tier the plan
 * is expired and must not be shown as if current.
 */
export function getPlanDisplay(
  profileTier: string,
  subscription: Pick<Subscription, "active" | "expires_at"> | null
): PlanDisplay {
  const tierLabel = TIER_LABELS[profileTier] || profileTier;
  const expired = profileTier !== "free" && subscription?.active === false;
  if (!expired) return { label: tierLabel, expired: false, showRenew: false };
  const when = subscription?.expires_at ? formatDate(subscription.expires_at) : null;
  return {
    label: when ? `${tierLabel} — expired ${when}` : `${tierLabel} — expired`,
    expired: true,
    showRenew: true,
  };
}
