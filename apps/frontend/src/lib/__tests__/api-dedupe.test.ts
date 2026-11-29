import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch, clearApiCache } from "../api";

function okJson(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("apiFetch GET de-duplication", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    clearApiCache();
  });

  it("shares one request between concurrent identical GETs", async () => {
    const fetchMock = vi.fn(async () => okJson({ id: 1 }));
    vi.stubGlobal("fetch", fetchMock);
    const results = await Promise.all(
      Array.from({ length: 15 }, () => apiFetch<{ id: number }>("/profile", { token: "t" })),
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(results.every((r) => r.id === 1)).toBe(true);
    // callers get independent copies
    expect(results[0]).not.toBe(results[1]);
  });

  it("serves /profile from a short cache, but not other paths", async () => {
    const fetchMock = vi.fn(async () => okJson({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/profile", { token: "t" });
    await apiFetch("/profile", { token: "t" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await apiFetch("/matches", { token: "t" });
    await apiFetch("/matches", { token: "t" });
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("does not share across tokens and clears after a write", async () => {
    const fetchMock = vi.fn(async () => okJson({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/profile", { token: "a" });
    await apiFetch("/profile", { token: "b" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await apiFetch("/profile", { token: "a", method: "PATCH", body: { full_name: "x" } });
    await apiFetch("/profile", { token: "a" });
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });

  it("does not cache failures", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "boom" }), { status: 500 }))
      .mockResolvedValueOnce(okJson({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiFetch("/subscription", { token: "t" })).rejects.toThrow();
    await expect(apiFetch("/subscription", { token: "t" })).resolves.toEqual({ ok: true });
  });
});
