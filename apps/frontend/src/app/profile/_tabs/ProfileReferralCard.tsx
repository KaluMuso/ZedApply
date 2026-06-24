"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import {
  referralsApi,
  type ReferralDashboard,
  type ReferralMilestoneProgress,
  type ReferralRewardRow,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { notify } from "@/lib/toast";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

function formatRewardValue(reward: ReferralRewardRow): string {
  if (reward.reward_type === "cash") {
    return `K${(reward.reward_value / 100).toLocaleString("en-ZM")}`;
  }
  if (reward.reward_type === "tier_promo") {
    return `${reward.reward_value} mo Starter`;
  }
  return `+${reward.reward_value} matches`;
}

function milestoneLabel(m: ReferralMilestoneProgress): string {
  if (m.reward_type === "cash") {
    return `${m.required_count} paid referrals → ${formatRewardValue({
      id: "",
      reward_type: "cash",
      reward_value: m.reward_value,
      milestone_count: 1,
      status: "credited",
      earned_at: "",
    })}`;
  }
  if (m.reward_type === "tier_promo") {
    return `${m.required_count} signups → ${m.reward_value} month Starter`;
  }
  return `${m.required_count} signups → +${m.reward_value} bonus matches`;
}

export function ProfileReferralCard({
  userId,
  userName,
  referralCode,
  referralSignupsCount = 0,
  referralQualifiedCount = 0,
}: {
  userId: string;
  userName?: string | null;
  referralCode: string;
  referralSignupsCount?: number;
  referralQualifiedCount?: number;
}) {
  const { token } = useAuth();
  const [copied, setCopied] = useState(false);
  const [dashboard, setDashboard] = useState<ReferralDashboard | null>(null);
  const code = (dashboard?.referral_code || referralCode).trim().toUpperCase();

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    referralsApi
      .getDashboard(token)
      .then((data) => {
        if (!cancelled) setDashboard(data);
      })
      .catch(() => {
        /* profile props remain fallback */
      });
    return () => {
      cancelled = true;
    };
  }, [token, userId]);

  const trackableLink = useMemo(() => {
    const path = dashboard?.trackable_invite_path;
    if (path) return `${API_BASE.replace(/\/$/, "")}${path}`;
    if (!code) return "";
    return `${API_BASE.replace(/\/$/, "")}/referrals/click/${encodeURIComponent(code)}`;
  }, [dashboard?.trackable_invite_path, code]);

  const inviteMessage = useMemo(() => {
    const who = userName?.trim() || "A friend";
    const codeLine = code ? ` Use code ${code} if asked.` : "";
    return `${who} invited you to ZedApply — AI job matching for Zambia.${codeLine} Sign up: ${trackableLink}`;
  }, [trackableLink, userName, code]);

  const copyLink = useCallback(async () => {
    if (!trackableLink) return;
    try {
      await navigator.clipboard.writeText(inviteMessage);
      setCopied(true);
      notify.custom.success("Invite link copied");
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      notify.error("Could not copy — select the link manually");
    }
  }, [trackableLink, inviteMessage]);

  const whatsappHref = useMemo(() => {
    if (!trackableLink) return "#";
    return `https://wa.me/?text=${encodeURIComponent(inviteMessage)}`;
  }, [trackableLink, inviteMessage]);

  const signups = dashboard?.signups_count ?? referralSignupsCount;
  const qualified = dashboard?.qualified_count ?? referralQualifiedCount;
  const clicks = dashboard?.clicks_count ?? 0;
  const bonusMatches = dashboard?.referral_match_bonus ?? 0;

  if (!code) {
    return (
      <div className="card p-6">
        <div className="eyebrow mb-2">Invite friends</div>
        <p className="text-sm" style={{ color: "var(--muted)" }}>
          Your referral code is being set up. Refresh the page in a moment.
        </p>
      </div>
    );
  }

  return (
    <div className="card p-6">
      <div className="eyebrow mb-2">Invite friends</div>
      <p className="text-sm mb-4 leading-relaxed" style={{ color: "var(--muted)" }}>
        Share ZedApply with people job hunting in Zambia. Earn bonus matches when friends
        subscribe, and unlock milestone rewards as your network grows.
      </p>

      <div
        className="rounded-lg border px-4 py-3 mb-4"
        style={{ borderColor: "var(--line)", background: "var(--bg-2)" }}
      >
        <div
          className="text-xs font-medium uppercase tracking-wider mb-1"
          style={{ color: "var(--muted)" }}
        >
          Your referral code
        </div>
        <div
          className="font-mono text-xl font-semibold tracking-widest"
          style={{ color: "var(--green-700)" }}
        >
          {code}
        </div>
        <div className="grid grid-cols-2 gap-2 mt-3 text-xs" style={{ color: "var(--muted)" }}>
          <div>
            <span className="font-semibold" style={{ color: "var(--ink-2)" }}>
              {clicks}
            </span>{" "}
            link {clicks === 1 ? "click" : "clicks"}
          </div>
          <div>
            <span className="font-semibold" style={{ color: "var(--ink-2)" }}>
              {signups}
            </span>{" "}
            {signups === 1 ? "signup" : "signups"}
          </div>
          <div>
            <span className="font-semibold" style={{ color: "var(--ink-2)" }}>
              {qualified}
            </span>{" "}
            paid {qualified === 1 ? "referral" : "referrals"}
          </div>
          <div>
            <span className="font-semibold" style={{ color: "var(--ink-2)" }}>
              +{bonusMatches}
            </span>{" "}
            bonus matches earned
          </div>
        </div>
      </div>

      {dashboard?.milestones?.length ? (
        <div className="mb-4 space-y-3">
          <div className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--muted)" }}>
            Milestones
          </div>
          {dashboard.milestones
            .filter((m) => m.is_active)
            .map((m) => (
              <div key={m.reward_type}>
                <div className="flex justify-between text-xs mb-1" style={{ color: "var(--muted)" }}>
                  <span>{milestoneLabel(m)}</span>
                  <span>{m.progress_pct}%</span>
                </div>
                <div
                  className="h-2 rounded-full overflow-hidden"
                  style={{ background: "var(--line)" }}
                >
                  <div
                    className="h-full rounded-full transition-all"
                    style={{
                      width: `${m.progress_pct}%`,
                      background: "var(--green-700)",
                    }}
                  />
                </div>
              </div>
            ))}
        </div>
      ) : null}

      {dashboard?.rewards?.length ? (
        <div className="mb-4">
          <div
            className="text-xs font-medium uppercase tracking-wider mb-2"
            style={{ color: "var(--muted)" }}
          >
            Rewards earned
          </div>
          <ul className="space-y-2 text-sm">
            {dashboard.rewards.slice(0, 5).map((reward) => (
              <li
                key={reward.id}
                className="flex items-center justify-between gap-2 rounded-md border px-3 py-2"
                style={{ borderColor: "var(--line)" }}
              >
                <span style={{ color: "var(--ink-2)" }}>{formatRewardValue(reward)}</span>
                <span className="text-xs capitalize" style={{ color: "var(--muted)" }}>
                  {reward.status.replace("_", " ")}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="flex flex-col gap-2">
        <button
          type="button"
          className="btn btn-primary w-full btn-sm"
          onClick={() => void copyLink()}
        >
          <Icon name={copied ? "check" : "link"} size={14} />
          {copied ? "Copied" : "Copy invite message"}
        </button>
        <a
          href={whatsappHref}
          target="_blank"
          rel="noopener noreferrer"
          className="btn btn-outline w-full btn-sm justify-center gap-1.5"
        >
          <Icon name="whatsapp" size={14} />
          Share on WhatsApp
        </a>
      </div>

      <p className="text-xs mt-3 leading-relaxed" style={{ color: "var(--muted)" }}>
        Your share link tracks clicks so we can credit you fairly. Bonus matches apply when a
        referred friend completes their first paid subscription.
      </p>
    </div>
  );
}
