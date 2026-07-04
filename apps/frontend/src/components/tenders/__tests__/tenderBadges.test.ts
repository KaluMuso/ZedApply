import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  authenticityBadgeSpec,
  closingCountdownSpec,
} from "../tenderBadges";

describe("authenticityBadgeSpec", () => {
  it("maps verified to a success 'Verified' pill", () => {
    const spec = authenticityBadgeSpec("verified");
    expect(spec?.label).toBe("Verified");
    expect(spec?.variant).toBe("success");
  });

  it("maps unverified to a muted 'Pending verification' pill", () => {
    const spec = authenticityBadgeSpec("unverified");
    expect(spec?.label).toBe("Pending verification");
    expect(spec?.variant).toBe("muted");
  });

  it("maps suspicious and fraudulent to a warning 'Flagged' pill", () => {
    for (const status of ["suspicious", "fraudulent"] as const) {
      const spec = authenticityBadgeSpec(status);
      expect(spec?.label).toBe("Flagged");
      expect(spec?.variant).toBe("warning");
    }
  });
});

describe("closingCountdownSpec", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-04T12:00:00Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("is muted 'TBC' when the closing date is missing", () => {
    expect(closingCountdownSpec(null)).toEqual({
      label: "Closing date TBC",
      variant: "muted",
    });
    expect(closingCountdownSpec(null, "long").label).toBe("Date TBC");
  });

  it("is danger once the tender has closed", () => {
    expect(closingCountdownSpec("2026-07-01T12:00:00Z")).toEqual({
      label: "Closed",
      variant: "danger",
    });
    expect(closingCountdownSpec("2026-07-03T11:00:00Z", "long").label).toBe(
      "Closed 1 day ago",
    );
    expect(closingCountdownSpec("2026-07-01T12:00:00Z", "long").label).toBe(
      "Closed 3 days ago",
    );
  });

  it("is danger when the tender closes today", () => {
    expect(closingCountdownSpec("2026-07-04T12:00:00Z")).toEqual({
      label: "Closes today",
      variant: "danger",
    });
    expect(closingCountdownSpec("2026-07-04T12:00:00Z", "long").label).toBe(
      "Closes today",
    );
  });

  it("is warning within 7 days", () => {
    expect(closingCountdownSpec("2026-07-05T12:00:00Z")).toEqual({
      label: "Closes in 1d",
      variant: "warning",
    });
    expect(closingCountdownSpec("2026-07-11T12:00:00Z")).toEqual({
      label: "Closes in 7d",
      variant: "warning",
    });
    expect(closingCountdownSpec("2026-07-05T12:00:00Z", "long").label).toBe(
      "Closes in 1 day",
    );
    expect(closingCountdownSpec("2026-07-09T12:00:00Z", "long").label).toBe(
      "Closes in 5 days",
    );
  });

  it("is muted beyond 7 days", () => {
    expect(closingCountdownSpec("2026-07-24T12:00:00Z")).toEqual({
      label: "Closes in 20d",
      variant: "muted",
    });
  });
});
