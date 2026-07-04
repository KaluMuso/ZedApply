"use client";

import { useCallback, useEffect, useState } from "react";
import {
  adminSocial,
  type AdminContentPost,
  type AdminSocialIntegration,
  type AdminChannelPublishLogRow,
} from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { notify } from "@/lib/toast";

const KIND_FILTERS = [
  { value: "", label: "All kinds" },
  { value: "cv_tip", label: "CV tips" },
  { value: "interview_tip", label: "Interview tips" },
  { value: "career_advice", label: "Career advice" },
  { value: "market_insight", label: "Market insights" },
  { value: "carousel", label: "Carousels" },
  { value: "reel_script", label: "Reel scripts" },
  { value: "tiktok_script", label: "TikTok scripts" },
];

function reviewStatus(post: AdminContentPost): string {
  const value = post.metadata?.review_status;
  return typeof value === "string" ? value : "pending";
}

function channelPublishedAt(post: AdminContentPost): string | null {
  const value = post.metadata?.channel_published_at;
  return typeof value === "string" ? value : null;
}

function assetLink(post: AdminContentPost): string | null {
  const design =
    post.metadata?.asset_image_url ?? post.metadata?.canva_design_url;
  const video = post.metadata?.seedance_video_url;
  if (typeof design === "string" && design) return design;
  if (typeof video === "string" && video) return video;
  return null;
}

export function SocialTab({ token }: { token: string }) {
  const [posts, setPosts] = useState<AdminContentPost[]>([]);
  const [log, setLog] = useState<AdminChannelPublishLogRow[]>([]);
  const [integrations, setIntegrations] = useState<AdminSocialIntegration[]>([]);
  const [kind, setKind] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [postsRes, logRes, integrationsRes] = await Promise.all([
        adminSocial.listPosts(token, { limit: 100, kind: kind || undefined }),
        adminSocial.publishLog(token, 30),
        adminSocial.integrations(token),
      ]);
      setPosts(postsRes.items);
      setLog(logRes.items);
      setIntegrations(integrationsRes.integrations);
    } catch {
      notify.error("Could not load social postings");
    } finally {
      setLoading(false);
    }
  }, [token, kind]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const setStatus = async (post: AdminContentPost, status: "approved" | "skipped") => {
    setBusyId(post.id);
    try {
      await adminSocial.setReviewStatus(token, post.id, status);
      setPosts((prev) =>
        prev.map((p) =>
          p.id === post.id
            ? { ...p, metadata: { ...(p.metadata ?? {}), review_status: status } }
            : p,
        ),
      );
    } catch {
      notify.error("Update failed");
    } finally {
      setBusyId(null);
    }
  };

  const publish = async (post: AdminContentPost) => {
    setBusyId(post.id);
    try {
      await adminSocial.publishToChannel(token, post.id);
      notify.success("Published to WhatsApp channel");
      void refresh();
    } catch {
      notify.error("Publish failed");
    } finally {
      setBusyId(null);
    }
  };

  const repostAll = async () => {
    setBusyId("__repost__");
    try {
      const res = await adminSocial.repostChannel(token);
      notify.success(
        `Published ${res.published}, skipped ${res.skipped}, failed ${res.failed}`,
      );
      void refresh();
    } catch {
      notify.error("Batch publish failed");
    } finally {
      setBusyId(null);
    }
  };

  const generateAsset = async (post: AdminContentPost) => {
    setBusyId(post.id);
    try {
      await adminSocial.generateAsset(token, post.id);
      notify.success("Asset generation started");
      void refresh();
    } catch (err) {
      notify.error(
        err instanceof Error ? err.message : "Asset generation unavailable",
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Asset integrations</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          {integrations.map((integration) => (
            <div
              key={integration.provider}
              className="rounded-lg border px-4 py-3 text-sm min-w-[220px]"
            >
              <div className="flex items-center justify-between gap-3">
                <span className="font-medium capitalize">{integration.provider}</span>
                <span
                  className={
                    integration.enabled
                      ? "text-emerald-500 text-xs font-semibold"
                      : "text-amber-500 text-xs font-semibold"
                  }
                >
                  {integration.enabled ? "Enabled" : "Not configured"}
                </span>
              </div>
              <div className="text-xs text-muted-foreground mt-1">
                {Object.entries(integration.configured_keys)
                  .map(([key, set]) => `${key}: ${set ? "set" : "missing"}`)
                  .join(" · ")}
              </div>
            </div>
          ))}
          {integrations.length === 0 && !loading ? (
            <p className="text-sm text-muted-foreground">
              Integration status unavailable.
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3">
          <CardTitle>Content queue</CardTitle>
          <div className="flex items-center gap-2">
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value)}
              className="h-9 rounded-md border bg-background px-2 text-sm"
            >
              {KIND_FILTERS.map((f) => (
                <option key={f.value} value={f.value}>
                  {f.label}
                </option>
              ))}
            </select>
            <Button variant="outline" size="sm" onClick={() => void refresh()}>
              Refresh
            </Button>
            <Button
              size="sm"
              onClick={() => void repostAll()}
              disabled={busyId === "__repost__"}
            >
              {busyId === "__repost__" ? "Publishing…" : "Publish queued"}
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {loading && posts.length === 0 ? (
            <p className="text-sm text-muted-foreground py-6">Loading…</p>
          ) : posts.length === 0 ? (
            <p className="text-sm text-muted-foreground py-6">
              No content posts yet. The content factory runs daily at 08:00 UTC —
              or trigger it from n8n.
            </p>
          ) : (
            <div className="space-y-3">
              {posts.map((post) => {
                const status = reviewStatus(post);
                const publishedAt = channelPublishedAt(post);
                const asset = assetLink(post);
                const busy = busyId === post.id;
                return (
                  <div key={post.id} className="rounded-lg border px-4 py-3">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <span className="rounded bg-muted px-1.5 py-0.5 font-mono">
                        {post.kind}
                      </span>
                      <span>{new Date(post.created_at).toLocaleString("en-ZM")}</span>
                      <span
                        className={
                          status === "approved"
                            ? "text-emerald-500 font-medium"
                            : status === "skipped"
                              ? "text-rose-400 font-medium"
                              : "text-amber-500 font-medium"
                        }
                      >
                        {status}
                      </span>
                      {publishedAt ? (
                        <span className="text-emerald-500">
                          published {new Date(publishedAt).toLocaleDateString("en-ZM")}
                        </span>
                      ) : null}
                      {asset ? (
                        <a
                          href={asset}
                          target="_blank"
                          rel="noreferrer"
                          className="underline"
                        >
                          asset
                        </a>
                      ) : null}
                    </div>
                    <div className="text-sm font-medium mt-1">{post.title}</div>
                    {post.body ? (
                      <p className="text-sm text-muted-foreground mt-1 whitespace-pre-wrap line-clamp-4">
                        {post.body}
                      </p>
                    ) : null}
                    <div className="flex flex-wrap gap-2 mt-3">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy || status === "approved"}
                        onClick={() => void setStatus(post, "approved")}
                      >
                        Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy || status === "skipped"}
                        onClick={() => void setStatus(post, "skipped")}
                      >
                        Skip
                      </Button>
                      <Button
                        size="sm"
                        disabled={busy || Boolean(publishedAt)}
                        onClick={() => void publish(post)}
                      >
                        {publishedAt ? "Published" : "Publish to WhatsApp"}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() => void generateAsset(post)}
                      >
                        Generate asset
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Channel publish log</CardTitle>
        </CardHeader>
        <CardContent>
          {log.length === 0 ? (
            <p className="text-sm text-muted-foreground py-4">
              No channel publishes recorded yet.
            </p>
          ) : (
            <div className="space-y-1 text-xs font-mono max-h-72 overflow-y-auto">
              {log.map((row, index) => (
                <div key={String(row.id ?? index)} className="rounded border px-2 py-1.5">
                  {JSON.stringify(row)}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
