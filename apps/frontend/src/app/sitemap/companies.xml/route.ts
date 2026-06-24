import { buildSitemapXml, formatSitemapLastmod } from "@/lib/sitemap-xml";

const BASE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") ||
  "https://www.zedapply.com";
const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export const revalidate = 3600;

interface SitemapCompanySlug {
  slug: string;
  lastmod: string | null;
}

async function fetchCompanySlugs(): Promise<SitemapCompanySlug[]> {
  try {
    const res = await fetch(`${API_BASE}/companies/sitemap`, {
      next: { revalidate },
      signal: AbortSignal.timeout(4000),
    });
    if (!res.ok) return [];
    const body = (await res.json()) as { slugs?: SitemapCompanySlug[] };
    return body.slugs ?? [];
  } catch {
    return [];
  }
}

export async function GET() {
  const slugs = (await fetchCompanySlugs()).slice(0, 50000);
  const xml = buildSitemapXml(
    slugs.map((company) => ({
      url: `${BASE_URL}/companies/${company.slug}`,
      lastmod: formatSitemapLastmod(company.lastmod),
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
