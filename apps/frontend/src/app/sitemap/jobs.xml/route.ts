import { buildSitemapXml, formatSitemapLastmod } from "@/lib/sitemap-xml";

const BASE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") ||
  "https://www.zedapply.com";
const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export const revalidate = 3600;

interface SitemapJobId {
  id: string;
  lastmod: string | null;
}

async function fetchJobIds(): Promise<SitemapJobId[]> {
  try {
    const res = await fetch(`${API_BASE}/jobs/sitemap`, {
      next: { revalidate },
      signal: AbortSignal.timeout(4000),
    });
    if (!res.ok) return [];
    const body = (await res.json()) as { ids?: SitemapJobId[] };
    return body.ids ?? [];
  } catch {
    return [];
  }
}

export async function GET() {
  const ids = (await fetchJobIds()).slice(0, 50000);
  const xml = buildSitemapXml(
    ids.map((job) => ({
      url: `${BASE_URL}/jobs/${job.id}`,
      lastmod: formatSitemapLastmod(job.lastmod),
      changefreq: "weekly",
      priority: 0.6,
    })),
  );

  return new Response(xml, {
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
      "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=86400",
    },
  });
}
