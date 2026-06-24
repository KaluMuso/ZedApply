export type SitemapUrlEntry = {
  url: string;
  lastmod?: string | null;
  changefreq?: string;
  priority?: number;
};

/** Build a sitemap.org XML document from URL entries. */
export function buildSitemapXml(entries: SitemapUrlEntry[]): string {
  const body = entries
    .map((entry) => {
      const parts = [`    <url>`, `      <loc>${escapeXml(entry.url)}</loc>`];
      if (entry.lastmod) {
        parts.push(`      <lastmod>${escapeXml(entry.lastmod)}</lastmod>`);
      }
      if (entry.changefreq) {
        parts.push(`      <changefreq>${entry.changefreq}</changefreq>`);
      }
      if (entry.priority != null) {
        parts.push(`      <priority>${entry.priority.toFixed(1)}</priority>`);
      }
      parts.push("    </url>");
      return parts.join("\n");
    })
    .join("\n");

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    body,
    "</urlset>",
  ].join("\n");
}

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

/** Normalise backend lastmod timestamps to W3C date format. */
export function formatSitemapLastmod(value: string | null | undefined): string | undefined {
  if (!value) return undefined;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return undefined;
  return date.toISOString();
}
