import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const mockList = vi.fn();
const mockMarkRead = vi.fn();
const mockReplace = vi.fn();

vi.mock("@/lib/auth", () => ({
  useAuth: () => ({
    token: "test-token",
    isAuthenticated: true,
    isLoading: false,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: vi.fn() }),
}));

vi.mock("@/lib/api", () => ({
  notifications: {
    list: (...args: unknown[]) => mockList(...args),
    markRead: (...args: unknown[]) => mockMarkRead(...args),
  },
}));

import { NotificationsPageClient } from "../NotificationsPageClient";

const now = new Date();
const items = [
  {
    id: "n1",
    type: "auto_match" as const,
    payload: { title: "3 new matches", body: "Warehouse Manager and 2 more", url: "/matches" },
    read_at: null,
    created_at: now.toISOString(),
  },
  {
    id: "n2",
    type: "system" as const,
    payload: { title: "Welcome to ZedApply" },
    read_at: now.toISOString(),
    created_at: new Date(now.getTime() - 86_400_000).toISOString(),
  },
];

describe("NotificationsPageClient", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockList.mockResolvedValue({ items, unread_count: 1 });
    mockMarkRead.mockResolvedValue({ notification: { ...items[0], read_at: now.toISOString() } });
  });

  it("renders notifications grouped by day", async () => {
    render(<NotificationsPageClient />);
    expect(await screen.findByText("3 new matches")).toBeInTheDocument();
    expect(screen.getByText("Welcome to ZedApply")).toBeInTheDocument();
    expect(screen.getByText("Today")).toBeInTheDocument();
    expect(screen.getByText("Yesterday")).toBeInTheDocument();
  });

  it("marks all notifications read", async () => {
    render(<NotificationsPageClient />);
    await screen.findByText("3 new matches");
    const button = screen.getByRole("button", { name: /mark all read/i });
    expect(button).toBeEnabled();
    await userEvent.click(button);
    await waitFor(() => expect(mockMarkRead).toHaveBeenCalledWith("test-token", "n1"));
    expect(mockMarkRead).toHaveBeenCalledTimes(1);
  });

  it("shows the empty state when there are no notifications", async () => {
    mockList.mockResolvedValue({ items: [], unread_count: 0 });
    render(<NotificationsPageClient />);
    expect(await screen.findByText("No notifications yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /mark all read/i })).toBeDisabled();
  });
});
