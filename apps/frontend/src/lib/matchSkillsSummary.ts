/**
 * Plain-text explanation of the skill gate (migrations 192/194): a job only counts
 * as a match when the user shares >= 3 skills, or >= 2 skills that are at least
 * 30% of the job's listed skills.
 */
export type SkillCountFields = {
  skills_matched_count?: number | null;
  job_skills_total?: number | null;
  matched_skills?: readonly string[] | null;
};

export function formatSkillsSummary(
  matchedCount: number | null | undefined,
  jobTotal: number | null | undefined,
): string | null {
  if (matchedCount == null || matchedCount <= 0) return null;
  if (jobTotal != null && jobTotal >= matchedCount) {
    return `You have ${matchedCount} of the ${jobTotal} skills this job asks for`;
  }
  return matchedCount === 1
    ? "You share 1 skill with this job"
    : `You share ${matchedCount} skills with this job`;
}

/** Summary for a match row; falls back to matched_skills.length when the API omits counts. */
export function skillsSummaryForMatch(match: SkillCountFields): string | null {
  const count = match.skills_matched_count ?? match.matched_skills?.length ?? 0;
  return formatSkillsSummary(count, match.job_skills_total);
}
