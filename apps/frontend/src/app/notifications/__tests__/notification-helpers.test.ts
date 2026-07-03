import { describe, expect, it } from "vitest";
import type { InAppNotification } from "@/lib/api";
import {
  dayLabel,
  groupByDay,
  notificationHref,
} from "../notification-helpers";

function notif(overrides: Partial<InAppNotification>): InAppNotification {
  return {
    id: "n1",
    type: "admin_broadcast",
    payload: {},
    read_at: null,
    created_at: new Date().toISOString(),
    ...overrides,
  };
}

describe("notificationHref", () => {
  it("uses internal payload url", () => {
    expect(notificationHref(notif({ payload: { url: "/matches/m1" } }))).toBe(
      "/matches/m1",
    );
  });

  it("rejects external and protocol-relative urls", () => {
    expect(
      notificationHref(notif({ payload: { url: "https://evil.example" } })),
    ).toBe("/dashboard");
    expect(
      notificationHref(notif({ payload: { url: "//evil.example" } })),
    ).toBe("/dashboard");
  });

  it("falls back to match deep link for web_push with match_id", () => {
    expect(
      notificationHref(notif({ type: "web_push", payload: { match_id: "m9" } })),
    ).toBe("/matches/m9");
  });

  it("defaults to dashboard", () => {
    expect(notificationHref(notif({}))).toBe("/dashboard");
  });
});

describe("groupByDay / dayLabel", () => {
  it("groups consecutive same-day items and labels today/yesterday", () => {
    const today = new Date();
    const yesterday = new Date(Date.now() - 24 * 60 * 60 * 1000);
    const groups = groupByDay([
      notif({ id: "a", created_at: today.toISOString() }),
      notif({ id: "b", created_at: today.toISOString() }),
      notif({ id: "c", created_at: yesterday.toISOString() }),
    ]);
    expect(groups).toHaveLength(2);
    expect(groups[0].items.map((i) => i.id)).toEqual(["a", "b"]);
    expect(dayLabel(groups[0].key)).toBe("Today");
    expect(dayLabel(groups[1].key)).toBe("Yesterday");
  });

  it("labels older dates with weekday and month", () => {
    const groups = groupByDay([
      notif({ id: "old", created_at: "2026-01-05T08:00:00Z" }),
    ]);
    expect(dayLabel(groups[0].key)).toMatch(/Jan/);
  });
});
