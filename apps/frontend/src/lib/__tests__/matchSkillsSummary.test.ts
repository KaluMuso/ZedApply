import { describe, expect, it } from "vitest";
import { formatSkillsSummary, skillsSummaryForMatch } from "@/lib/matchSkillsSummary";

describe("formatSkillsSummary", () => {
  it("shows have-of-total when the job total is known", () => {
    expect(formatSkillsSummary(5, 15)).toBe("You have 5 of the 15 skills this job asks for");
  });
  it("falls back to shared wording when the total is unknown", () => {
    expect(formatSkillsSummary(5, null)).toBe("You share 5 skills with this job");
    expect(formatSkillsSummary(1, undefined)).toBe("You share 1 skill with this job");
  });
  it("does not claim 'of N' when matched exceeds the job total", () => {
    expect(formatSkillsSummary(4, 3)).toBe("You share 4 skills with this job");
  });
  it("returns null with no shared skills", () => {
    expect(formatSkillsSummary(0, 10)).toBeNull();
    expect(formatSkillsSummary(null, null)).toBeNull();
  });
  it("uses API counts, else matched_skills length", () => {
    expect(skillsSummaryForMatch({ skills_matched_count: 2, job_skills_total: 5 })).toBe(
      "You have 2 of the 5 skills this job asks for",
    );
    expect(skillsSummaryForMatch({ matched_skills: ["a", "b", "c"] })).toBe(
      "You share 3 skills with this job",
    );
  });
});
