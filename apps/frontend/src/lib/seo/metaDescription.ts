/**
 * Meta/OG description sanitizer for job pages.
 *
 * Scraped job descriptions carry markdown artifacts ("## Overview",
 * "### DUTIES AND RESPONSIBILITIES", "**bold**") that were showing up
 * verbatim in WhatsApp link previews. This strips HTML + markdown
 * markers, collapses whitespace, and truncates on a word boundary so
 * the preview reads like a sentence, not a document outline.
 */

const DEFAULT_MAX = 160;

/** Strip HTML tags + markdown structure markers; collapse whitespace. */
export function stripDescriptionMarkup(raw: string | null | undefined): string {
  if (!raw) return "";
  return (
    raw
      // HTML tags → space (same treatment as cleanForJobSchema).
      .replace(/<[^>]+>/g, " ")
      // Markdown heading markers at line starts: "## Overview" → "Overview".
      .replace(/^\s{0,3}#{1,6}\s*/gm, "")
      // List bullets at line starts: "- item" / "* item" / "• item".
      .replace(/^\s{0,3}[-*•+]\s+/gm, "")
      // Bold/italic/code emphasis markers anywhere: **x**, __x__, *x*, `x`.
      .replace(/[*_`]+/g, "")
      // Whitespace (incl. the newlines that separated headings) → one space.
      .replace(/\s+/g, " ")
      .trim()
  );
}

/**
 * Sanitized description truncated to ~`max` chars, ending on a word
 * boundary with an ellipsis. Returns "" for empty input so callers can
 * `||`-fall back to a constructed description.
 */
export function buildMetaDescription(
  raw: string | null | undefined,
  max: number = DEFAULT_MAX,
): string {
  const text = stripDescriptionMarkup(raw);
  if (text.length <= max) return text;
  const slice = text.slice(0, max);
  // Cut back to the last full word unless that would gut the string.
  const lastSpace = slice.lastIndexOf(" ");
  const clipped = lastSpace > max * 0.5 ? slice.slice(0, lastSpace) : slice;
  return clipped.replace(/[\s,;:.!?-]+$/, "") + "…";
}
