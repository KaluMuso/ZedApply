"use client";

import { useCallback, useMemo, useState } from "react";
import {
  adminNotifications,
  type AdminNotificationCampaignSummary,
  type AdminNotificationCreate,
} from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { notify } from "@/lib/toast";
import { CampaignHistory } from "./CampaignHistory";

const TIERS = [
  { value: "free", label: "Free" },
  { value: "starter", label: "Starter" },
  { value: "professional", label: "Professional" },
  { value: "super_standard", label: "Super Standard" },
] as const;

type TargetAudience = "all" | "tier" | "location" | "activity" | "alert_frequency";

const SEGMENT_AUDIENCES: readonly TargetAudience[] = [
  "location",
  "activity",
  "alert_frequency",
];

const ACTIVITY_OPTIONS = [
  { value: "active", label: "Active (last 30 days)" },
  { value: "dormant", label: "Dormant (30+ days / never)" },
] as const;

const FREQUENCY_OPTIONS = [
  { value: "daily", label: "Daily digest" },
  { value: "weekly", label: "Weekly digest" },
  { value: "instant", label: "Instant alerts" },
] as const;

export function NotificationsTab({ token }: { token: string }) {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [url, setUrl] = useState("/matches");
  const [targetAudience, setTargetAudience] = useState<TargetAudience>("all");
  const [targetTier, setTargetTier] = useState<string>("starter");
  const [segmentValue, setSegmentValue] = useState<string>("");
  const [skillsInput, setSkillsInput] = useState<string>("");
  const [isSponsored, setIsSponsored] = useState(false);
  const [advertiserName, setAdvertiserName] = useState("");
  const [advertiserLogoUrl, setAdvertiserLogoUrl] = useState("");
  const [clickUrl, setClickUrl] = useState("");
  const [scheduleEnabled, setScheduleEnabled] = useState(false);
  const [scheduledAt, setScheduledAt] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [lastResult, setLastResult] = useState<string | null>(null);
  const [watchCampaignId, setWatchCampaignId] = useState<string | null>(null);

  const handleCampaignSettled = useCallback(
    (campaign: AdminNotificationCampaignSummary) => {
      setWatchCampaignId(null);
      const summary =
        `Sent ${campaign.recipients_sent} · ` +
        `Skipped ${campaign.recipients_skipped} (no push subscription)` +
        (campaign.recipients_failed > 0
          ? ` · Failed ${campaign.recipients_failed}`
          : "");
      setLastResult(summary);
      if (campaign.status === "failed") {
        notify.error(`Campaign failed — ${summary}`);
      } else {
        notify.success(summary);
      }
    },
    []
  );

  const preview = useMemo(
    () => ({
      title: title.trim() || "Notification title",
      body: body.trim() || "Your message will appear here.",
      url: url.trim() || "/matches",
    }),
    [title, body, url]
  );

  const isSegment = SEGMENT_AUDIENCES.includes(targetAudience);
  const audienceLabel = (() => {
    if (targetAudience === "all") return "All users";
    if (targetAudience === "tier")
      return `Tier: ${TIERS.find((t) => t.value === targetTier)?.label ?? targetTier}`;
    if (targetAudience === "location")
      return `Location: ${segmentValue || "—"}`;
    if (targetAudience === "activity")
      return `Activity: ${ACTIVITY_OPTIONS.find((o) => o.value === segmentValue)?.label ?? "—"}`;
    return `Frequency: ${FREQUENCY_OPTIONS.find((o) => o.value === segmentValue)?.label ?? "—"}`;
  })();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !body.trim()) {
      notify.error("Title and body are required");
      return;
    }
    if (targetAudience === "tier" && !targetTier) {
      notify.error("Select a subscription tier");
      return;
    }
    if (isSegment && !segmentValue.trim()) {
      notify.error("Enter a value for the selected segment");
      return;
    }
    if (isSponsored && (!advertiserName.trim() || !/^https?:\/\//.test(clickUrl.trim()))) {
      notify.error("Sponsored ads need an advertiser name and an http(s) click URL");
      return;
    }

    const skills = skillsInput
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const payload: AdminNotificationCreate = {
      title: title.trim(),
      body: body.trim(),
      url: url.trim() || undefined,
      target_audience: targetAudience,
      target_tier: targetAudience === "tier" ? targetTier : undefined,
      segment_value: isSegment ? segmentValue.trim() : undefined,
      target_skills: skills.length ? skills : undefined,
      is_sponsored: isSponsored || undefined,
      advertiser_name: isSponsored ? advertiserName.trim() : undefined,
      advertiser_logo_url:
        isSponsored && advertiserLogoUrl.trim() ? advertiserLogoUrl.trim() : undefined,
      click_url: isSponsored ? clickUrl.trim() : undefined,
      scheduled_at:
        scheduleEnabled && scheduledAt
          ? new Date(scheduledAt).toISOString()
          : undefined,
    };

    setSubmitting(true);
    setLastResult(null);
    try {
      const result = await adminNotifications.create(token, payload);
      setLastResult(result.message);
      notify.success(result.message);
      if (result.status === "sending") {
        setWatchCampaignId(result.campaign_id);
      }
    } catch (err) {
      notify.error(err instanceof Error ? err.message : "Failed to send notification");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Compose notification</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="space-y-4" onSubmit={(e) => void handleSubmit(e)}>
            <div className="space-y-2">
              <label htmlFor="notif-title" className="text-sm font-medium">
                Title
              </label>
              <Input
                id="notif-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                maxLength={120}
                placeholder="Strong matches this week"
              />
            </div>
            <div className="space-y-2">
              <label htmlFor="notif-body" className="text-sm font-medium">
                Message
              </label>
              <textarea
                id="notif-body"
                className="min-h-[100px] w-full rounded-md border border-border bg-surface-elevated px-4 py-2 text-base text-ink transition-colors duration-base ease-out-soft outline-none placeholder:text-ink-muted focus-visible:border-primary-500 focus-visible:shadow-ring disabled:cursor-not-allowed disabled:opacity-50 dark:border-border-dark dark:bg-surface-dark-elevated dark:text-ink-dark dark:placeholder:text-ink-dark-muted md:text-body"
                value={body}
                onChange={(e) => setBody(e.target.value)}
                maxLength={500}
                rows={4}
                placeholder="Tap to see roles that fit your CV."
              />
            </div>
            <div className="space-y-2">
              <label htmlFor="notif-url" className="text-sm font-medium">
                Deep link (optional)
              </label>
              <Input
                id="notif-url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="/matches"
              />
            </div>
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium">Audience</legend>
              {(
                [
                  ["all", "All users"],
                  ["tier", "By subscription tier"],
                  ["location", "By location / province"],
                  ["activity", "By activity"],
                  ["alert_frequency", "By alert frequency"],
                ] as const
              ).map(([value, label]) => (
                <label key={value} className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="audience"
                    checked={targetAudience === value}
                    onChange={() => {
                      setTargetAudience(value);
                      setSegmentValue("");
                    }}
                  />
                  {label}
                </label>
              ))}
              {targetAudience === "tier" ? (
                <select
                  className="mt-2 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  value={targetTier}
                  onChange={(e) => setTargetTier(e.target.value)}
                >
                  {TIERS.map((tier) => (
                    <option key={tier.value} value={tier.value}>
                      {tier.label}
                    </option>
                  ))}
                </select>
              ) : null}
              {targetAudience === "location" ? (
                <Input
                  className="mt-2"
                  value={segmentValue}
                  onChange={(e) => setSegmentValue(e.target.value)}
                  placeholder="e.g. Lusaka, Copperbelt"
                  aria-label="Location or province"
                />
              ) : null}
              {targetAudience === "activity" || targetAudience === "alert_frequency" ? (
                <select
                  className="mt-2 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  value={segmentValue}
                  onChange={(e) => setSegmentValue(e.target.value)}
                  aria-label="Segment value"
                >
                  <option value="">Select…</option>
                  {(targetAudience === "activity"
                    ? ACTIVITY_OPTIONS
                    : FREQUENCY_OPTIONS
                  ).map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              ) : null}
            </fieldset>
            <div className="space-y-2">
              <label htmlFor="notif-skills" className="text-sm font-medium">
                Target skills (optional, comma-separated)
              </label>
              <Input
                id="notif-skills"
                value={skillsInput}
                onChange={(e) => setSkillsInput(e.target.value)}
                placeholder="e.g. welding, accounting"
              />
              <p className="text-xs text-muted-foreground">
                ANDs with the audience — only users whose CV lists any of these skills.
              </p>
            </div>

            <fieldset className="space-y-3 rounded-md border border-border/60 p-3">
              <label className="flex items-center gap-2 text-sm font-medium">
                <input
                  type="checkbox"
                  checked={isSponsored}
                  onChange={(e) => setIsSponsored(e.target.checked)}
                />
                Sponsored ad (paid placement from another company)
              </label>
              {isSponsored ? (
                <div className="space-y-2">
                  <Input
                    value={advertiserName}
                    onChange={(e) => setAdvertiserName(e.target.value)}
                    placeholder="Advertiser name (shown as 'Sponsored · …')"
                    aria-label="Advertiser name"
                  />
                  <Input
                    value={advertiserLogoUrl}
                    onChange={(e) => setAdvertiserLogoUrl(e.target.value)}
                    placeholder="Advertiser logo URL (optional)"
                    aria-label="Advertiser logo URL"
                  />
                  <Input
                    value={clickUrl}
                    onChange={(e) => setClickUrl(e.target.value)}
                    placeholder="https://advertiser.example/landing (external click URL)"
                    aria-label="External click URL"
                  />
                  <p className="text-xs text-muted-foreground">
                    Clicks route through a tracker (counted for billing) then to this URL.
                  </p>
                </div>
              ) : null}
            </fieldset>

            <div className="space-y-2">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={scheduleEnabled}
                  onChange={(e) => setScheduleEnabled(e.target.checked)}
                />
                Schedule for later
              </label>
              {scheduleEnabled ? (
                <Input
                  type="datetime-local"
                  value={scheduledAt}
                  onChange={(e) => setScheduledAt(e.target.value)}
                />
              ) : null}
            </div>
            <Button type="submit" disabled={submitting}>
              {submitting
                ? "Sending…"
                : scheduleEnabled
                  ? "Schedule notification"
                  : "Send now"}
            </Button>
            {lastResult ? (
              <p className="text-sm text-muted-foreground">{lastResult}</p>
            ) : null}
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Preview</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">Audience: {audienceLabel}</p>
          <div className="rounded-lg border bg-muted/40 p-4 shadow-sm">
            <div className="flex items-start gap-3">
              {/* Matches the push payload: advertiser logo for sponsored ads,
                  otherwise the real ZedApply notification icon. */}
              <img
                src={
                  isSponsored && advertiserLogoUrl.trim()
                    ? advertiserLogoUrl.trim()
                    : "/icons/icon-192.svg"
                }
                alt={isSponsored ? advertiserName || "Advertiser" : "ZedApply"}
                className="h-10 w-10 shrink-0 rounded-md border bg-background object-cover"
              />
              <div className="min-w-0 space-y-1.5">
                <p className="text-xs text-muted-foreground">
                  {isSponsored
                    ? `Sponsored · ${advertiserName.trim() || "Advertiser"}`
                    : "ZedApply · now"}
                </p>
                <p className="font-semibold leading-snug">{preview.title}</p>
                <p className="text-sm text-muted-foreground">{preview.body}</p>
                <span className="inline-flex max-w-full items-center gap-1 truncate rounded-md border bg-background px-2 py-0.5 text-xs text-primary">
                  <span aria-hidden>🔗</span>
                  <span className="truncate">
                    {isSponsored ? clickUrl.trim() || "advertiser URL" : preview.url}
                  </span>
                </span>
              </div>
            </div>
          </div>
          <p className="text-xs text-muted-foreground">
            Web Push delivery requires users to have enabled browser notifications.
            Users without an active subscription are marked skipped.
          </p>
        </CardContent>
      </Card>

      <div className="lg:col-span-2">
        <CampaignHistory
          token={token}
          watchCampaignId={watchCampaignId}
          onSettled={handleCampaignSettled}
        />
      </div>
    </div>
  );
}
