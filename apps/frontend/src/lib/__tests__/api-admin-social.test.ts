import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { adminSocial } from "../api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

function jsonResponse(body: unknown, init: { status?: number } = {}) {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("adminSocial api client", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
    localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lists content posts with filters", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ items: [] }));
    await adminSocial.listPosts("tok", { limit: 25, kind: "cv_tip" });
    const [url] = vi.mocked(fetch).mock.calls[0] as [string];
    expect(url).toBe(
      `${API_BASE}/admin/social/content-posts?limit=25&kind=cv_tip`,
    );
  });

  it("lists content posts without filters", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ items: [] }));
    await adminSocial.listPosts("tok");
    const [url] = vi.mocked(fetch).mock.calls[0] as [string];
    expect(url).toBe(`${API_BASE}/admin/social/content-posts`);
  });

  it("updates review status via PATCH", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ id: "p1", review_status: "approved" }),
    );
    await adminSocial.setReviewStatus("tok", "p1", "approved");
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/admin/social/content-posts/p1`);
    expect(init.method).toBe("PATCH");
    expect(init.body).toBe(JSON.stringify({ review_status: "approved" }));
  });

  it("publishes a post to the channel", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ id: "p1", result: {} }));
    await adminSocial.publishToChannel("tok", "p1");
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `${API_BASE}/admin/social/content-posts/p1/publish-channel`,
    );
    expect(init.method).toBe("POST");
  });

  it("fetches the publish log", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ items: [] }));
    await adminSocial.publishLog("tok", 10);
    const [url] = vi.mocked(fetch).mock.calls[0] as [string];
    expect(url).toBe(`${API_BASE}/admin/social/publish-log?limit=10`);
  });

  it("fetches integrations status", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ integrations: [] }));
    await adminSocial.integrations("tok");
    const [url] = vi.mocked(fetch).mock.calls[0] as [string];
    expect(url).toBe(`${API_BASE}/admin/social/integrations`);
  });

  it("requests asset generation", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ id: "p1", asset: { status: "pending" } }),
    );
    await adminSocial.generateAsset("tok", "p1");
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `${API_BASE}/admin/social/content-posts/p1/generate-asset`,
    );
    expect(init.method).toBe("POST");
  });
});
