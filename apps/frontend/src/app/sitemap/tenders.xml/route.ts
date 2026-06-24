import { buildSitemapXml, formatSitemapLastmod } from "@/lib/sitemap-xml";

const BASE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") ||
  "https://www.zedapply.com";
const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export const revalidate = 3600;

interface SitemapTenderId {
  id: string;
  lastmod: string | null;
}

async function fetchTenderIds(): Promise<SitemapTenderId[]> {
  try {
    const res = await fetch(`${API_BASE}/tenders/sitemap`, {
      next: { revalidate },
      signal: AbortSignal.timeout(4000),
    });
    if (!res.ok) return [];
    const body = (await res.json()) as { ids?: SitemapTenderId[] };
    return body.ids ?? [];
  } catch {
    return [];
  }
}

export async function GET() {
  const ids = (await fetchTenderIds()).slice(0, 50000);
  const xml = buildSitemapXml(
    ids.map((tender) => ({
      url: `${BASE_URL}/tenders/${tender.id}`,
      lastmod: formatSitemapLastmod(tender.lastmod),
      changefreq: "weekly",
      priority: 0.65,
    })),
  );

  return new Response(xml, {
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
      "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=86400",
    },
  });
}
