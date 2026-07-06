import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import TenderCard, { isTenderClosed } from "../TenderCard";
import type { TenderListItem } from "@/lib/tenders-api";

const DAY_MS = 24 * 60 * 60 * 1000;

function tender(overrides: Partial<TenderListItem> = {}): TenderListItem {
  return {
    id: "t1",
    title: "Supply of Laboratory Reagents",
    procuring_entity: "Ministry of Health",
    procuring_entity_verified: true,
    category: null,
    sector: "Health",
    tender_type: "Open bidding",
    funding_source: null,
    reference_number: "MOH/2026/017",
    province: "Lusaka",
    closing_date: new Date(Date.now() + 10 * DAY_MS).toISOString(),
    opening_date: null,
    pre_bid_meeting_at: null,
    estimated_value_min_ngwee: 5_000_000,
    estimated_value_max_ngwee: null,
    bid_security_amount_ngwee: null,
    bid_security_currency: null,
    document_fee_ngwee: null,
    authenticity_status: "verified",
    is_active: true,
    created_at: null,
    ...overrides,
  };
}

describe("isTenderClosed", () => {
  it("is false for future or unknown closing dates", () => {
    expect(isTenderClosed(tender())).toBe(false);
    expect(isTenderClosed({ closing_date: "" })).toBe(false);
    expect(isTenderClosed({ closing_date: "not-a-date" })).toBe(false);
  });

  it("is true for past closing dates", () => {
    expect(
      isTenderClosed({
        closing_date: new Date(Date.now() - 3 * DAY_MS).toISOString(),
      }),
    ).toBe(true);
  });
});

describe("TenderCard closed state", () => {
  it("greys out past tenders and shows a Closed text pill", () => {
    render(
      <TenderCard
        tender={tender({
          closing_date: new Date(Date.now() - 3 * DAY_MS).toISOString(),
        })}
      />,
    );
    const card = screen.getByTestId("tender-card");
    expect(card.className).toContain("opacity-60");
    // Closed state must be conveyed by text, not colour alone.
    expect(screen.getByText("Closed")).toBeInTheDocument();
  });

  it("renders open tenders at full opacity with a countdown pill", () => {
    render(<TenderCard tender={tender()} />);
    const card = screen.getByTestId("tender-card");
    expect(card.className).not.toContain("opacity-60");
    expect(screen.getByText(/Closes in \d+d/)).toBeInTheDocument();
    expect(screen.queryByText("Closed")).not.toBeInTheDocument();
  });

  it("also greys the inline variant", () => {
    render(
      <TenderCard
        inline
        tender={tender({
          closing_date: new Date(Date.now() - 1 * DAY_MS).toISOString(),
        })}
      />,
    );
    expect(screen.getByTestId("tender-card").className).toContain("opacity-60");
  });
});
