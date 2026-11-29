import { describe, expect, it } from "vitest";
import { formatDateLusaka, formatDateTimeLusaka } from "../format-date-lusaka";

describe("format-date-lusaka", () => {
  it("formats in CAT regardless of host timezone (rolls past UTC midnight)", () => {
    expect(formatDateLusaka("2026-11-29T22:30:00Z")).toBe("30/11/2026");
    expect(formatDateTimeLusaka("2026-11-29T22:30:00Z")).toBe("30/11/2026, 00:30");
  });
  it("returns a dash for missing or invalid input", () => {
    expect(formatDateLusaka(null)).toBe("—");
    expect(formatDateLusaka("nope")).toBe("—");
    expect(formatDateTimeLusaka(undefined)).toBe("—");
  });
});
