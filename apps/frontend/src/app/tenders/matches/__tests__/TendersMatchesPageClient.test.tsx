import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

const router = { push: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));
vi.mock("@/lib/auth", () => ({
  useAuth: () => ({ token: "tok", isAuthenticated: true }),
}));

const getProfile = vi.fn();
vi.mock("@/lib/business-profile-api", () => ({
  businessProfileApi: { get: (...a: unknown[]) => getProfile(...a) },
}));

import TendersMatchesPageClient from "../TendersMatchesPageClient";

describe("TendersMatchesPageClient", () => {
  it("prompts to create a business profile when none exists (404 -> null)", async () => {
    getProfile.mockResolvedValue(null);
    render(<TendersMatchesPageClient />);
    await waitFor(() =>
      expect(screen.getByText(/create your business profile/i)).toBeInTheDocument(),
    );
    expect(screen.getByRole("link", { name: /create business profile/i })).toHaveAttribute(
      "href",
      "/settings/business-profile",
    );
  });
});
