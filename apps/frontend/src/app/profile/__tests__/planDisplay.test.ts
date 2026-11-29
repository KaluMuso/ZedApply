import { describe, expect, it } from "vitest";
import { getPlanDisplay } from "../planDisplay";

describe("getPlanDisplay", () => {
  it("shows the plain tier label when active", () => {
    const r = getPlanDisplay("super_standard", { active: true, expires_at: "2026-12-22T00:00:00Z" });
    expect(r).toEqual({ label: "Super Standard (K500/mo)", expired: false, showRenew: false });
  });

  it("shows expiry date and renew when the subscription lapsed", () => {
    const r = getPlanDisplay("super_standard", { active: false, expires_at: "2026-07-22T10:00:00Z" });
    expect(r.expired).toBe(true);
    expect(r.showRenew).toBe(true);
    expect(r.label).toBe("Super Standard (K500/mo) — expired 22 Jul 2026");
  });

  it("handles a lapsed plan with no expiry date", () => {
    const r = getPlanDisplay("starter", { active: false, expires_at: null });
    expect(r.label).toBe("Starter (K125/mo) — expired");
  });

  it("never marks the free tier as expired", () => {
    expect(getPlanDisplay("free", { active: false, expires_at: null }).expired).toBe(false);
  });

  it("falls back to the profile tier when subscription has not loaded", () => {
    expect(getPlanDisplay("professional", null)).toEqual({
      label: "Professional (K250/mo)",
      expired: false,
      showRenew: false,
    });
  });

  it("passes through unknown tier names", () => {
    expect(getPlanDisplay("mystery", null).label).toBe("mystery");
  });
});
