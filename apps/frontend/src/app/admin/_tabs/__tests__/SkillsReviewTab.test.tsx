import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SkillsReviewTab } from "../SkillsReviewTab";

vi.mock("@/lib/api", () => ({
  adminSkills: {
    reviewQueue: vi.fn().mockResolvedValue({
      suggestions: [
        {
          candidate_id: "cand-1",
          candidate_name: "reactjs",
          suggested_id: "canon-1",
          suggested_name: "react",
          similarity: 0.92,
          occurrences: 14,
          method: "trgm",
        },
        {
          candidate_id: "cand-2",
          candidate_name: "ms excel",
          suggested_id: "canon-2",
          suggested_name: "microsoft excel",
          similarity: 0.78,
          occurrences: 3,
          method: "embedding",
        },
      ],
    }),
    merge: vi.fn().mockResolvedValue({
      candidate_id: "cand-1",
      into_id: "canon-1",
      job_skills_moved: 5,
      job_skills_deduped: 1,
      user_skills_moved: 2,
      user_skills_deduped: 0,
      alias_added: "reactjs",
    }),
    dismiss: vi.fn().mockResolvedValue({ candidate_id: "cand-2", dismissed: true }),
  },
}));

import { adminSkills } from "@/lib/api";

describe("SkillsReviewTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders suggestion rows with candidate, canonical, method and occurrences", async () => {
    render(<SkillsReviewTab token="fake" />);

    await waitFor(() => {
      expect(screen.getByText("reactjs")).toBeInTheDocument();
    });
    expect(screen.getByText("react")).toBeInTheDocument();
    expect(screen.getByText("ms excel")).toBeInTheDocument();
    expect(screen.getByText("microsoft excel")).toBeInTheDocument();
    // Method chips + similarity bars + occurrence counts
    expect(screen.getByText("trgm")).toBeInTheDocument();
    expect(screen.getByText("embedding")).toBeInTheDocument();
    expect(screen.getByText("92%")).toBeInTheDocument();
    expect(screen.getByText("14")).toBeInTheDocument();
    expect(adminSkills.reviewQueue).toHaveBeenCalledWith("fake");
  });

  it("merges a candidate into the suggested canonical and drops the row", async () => {
    const user = userEvent.setup();
    render(<SkillsReviewTab token="fake" />);

    await waitFor(() => {
      expect(screen.getByText("reactjs")).toBeInTheDocument();
    });

    const [mergeFirst] = screen.getAllByRole("button", { name: /^Merge$/ });
    await user.click(mergeFirst);

    await waitFor(() => {
      expect(adminSkills.merge).toHaveBeenCalledWith("fake", "cand-1", "canon-1");
    });
    await waitFor(() => {
      expect(screen.queryByText("reactjs")).not.toBeInTheDocument();
    });
    // The other row is untouched
    expect(screen.getByText("ms excel")).toBeInTheDocument();
  });

  it("dismisses via Create new (keeps candidate as its own canonical)", async () => {
    const user = userEvent.setup();
    render(<SkillsReviewTab token="fake" />);

    await waitFor(() => {
      expect(screen.getByText("ms excel")).toBeInTheDocument();
    });

    const createButtons = screen.getAllByRole("button", { name: /Create new/i });
    await user.click(createButtons[1]);

    await waitFor(() => {
      expect(adminSkills.dismiss).toHaveBeenCalledWith("fake", "cand-2");
    });
    await waitFor(() => {
      expect(screen.queryByText("ms excel")).not.toBeInTheDocument();
    });
  });

  it("skips a row client-side without calling the API", async () => {
    const user = userEvent.setup();
    render(<SkillsReviewTab token="fake" />);

    await waitFor(() => {
      expect(screen.getByText("reactjs")).toBeInTheDocument();
    });

    const [skipFirst] = screen.getAllByRole("button", { name: /^Skip$/ });
    await user.click(skipFirst);

    expect(adminSkills.dismiss).not.toHaveBeenCalled();
    expect(screen.queryByText("reactjs")).not.toBeInTheDocument();
    expect(screen.getByText("ms excel")).toBeInTheDocument();
  });

  it("shows the empty state when the queue is empty", async () => {
    vi.mocked(adminSkills.reviewQueue).mockResolvedValueOnce({ suggestions: [] });
    render(<SkillsReviewTab token="fake" />);

    await waitFor(() => {
      expect(screen.getByText(/Review queue is empty/i)).toBeInTheDocument();
    });
  });
});
