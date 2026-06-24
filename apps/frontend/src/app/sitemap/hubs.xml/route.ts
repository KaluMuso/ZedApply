import { buildSitemapXml } from "@/lib/sitemap-xml";
import { getAllHubSitemapEntries } from "@/lib/seo/sitemap-urls";

export const revalidate = 3600;

export async function GET() {
  const now = new Date().toISOString();
  const xml = buildSitemapXml(
    getAllHubSitemapEntries().map((entry) => ({
      url: entry.url,
      lastmod: now,
      changefreq: entry.changeFrequency,
      priority: entry.priority,
    })),
  );

  return new Response(xml, {
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
      "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=86400",
    },
  });
}
