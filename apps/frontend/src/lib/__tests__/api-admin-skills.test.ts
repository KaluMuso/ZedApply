import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { adminSkills } from "../api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

function jsonResponse(body: unknown, init: { status?: number } = {}) {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("adminSkills api client", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
    localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("fetches the review queue with a default limit", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ suggestions: [] }));
    await adminSkills.reviewQueue("tok");
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/admin/skills/review-queue?limit=20`);
    expect(init.method ?? "GET").toBe("GET");
  });

  it("passes a custom limit to the review queue", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ suggestions: [] }));
    await adminSkills.reviewQueue("tok", 5);
    const [url] = vi.mocked(fetch).mock.calls[0] as [string];
    expect(url).toBe(`${API_BASE}/admin/skills/review-queue?limit=5`);
  });

  it("merges a candidate into a canonical skill via POST", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({
        candidate_id: "cand-1",
        into_id: "canon-1",
        job_skills_moved: 5,
        job_skills_deduped: 1,
        user_skills_moved: 2,
        user_skills_deduped: 0,
        alias_added: "reactjs",
      }),
    );
    const res = await adminSkills.merge("tok", "cand-1", "canon-1");
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/admin/skills/cand-1/merge`);
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ into_id: "canon-1" }));
    expect(res.alias_added).toBe("reactjs");
  });

  it("url-encodes candidate ids on merge", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({}));
    await adminSkills.merge("tok", "a/b c", "canon-1");
    const [url] = vi.mocked(fetch).mock.calls[0] as [string];
    expect(url).toBe(`${API_BASE}/admin/skills/a%2Fb%20c/merge`);
  });

  it("dismisses a candidate via POST", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ candidate_id: "cand-2", dismissed: true }),
    );
    const res = await adminSkills.dismiss("tok", "cand-2");
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/admin/skills/cand-2/dismiss`);
    expect(init.method).toBe("POST");
    expect(res.dismissed).toBe(true);
  });
});
