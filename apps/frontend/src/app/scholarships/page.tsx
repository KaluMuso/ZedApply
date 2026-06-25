import type { Metadata } from "next";
import Link from "next/link";
import { SeoConversionCta } from "@/components/seo/SeoConversionCta";
import { SCHOLARSHIP_HUBS } from "@/lib/seo/scholarships";
import { buildCollectionPageJsonLd } from "@/lib/seo-jsonld";
import { pageMetadata } from "@/lib/site-metadata";

export const revalidate = 3600;

export const metadata: Metadata = pageMetadata({
  title: "Scholarships in Zambia",
  description:
    "Scholarships, bursaries, and funding opportunities for Zambian students — curated guides on ZedApply.",
  path: "/scholarships",
});

export default function ScholarshipsPage() {
  const jsonLd = buildCollectionPageJsonLd({
    name: "Scholarships in Zambia",
    description: "Scholarship and bursary guides for Zambian students.",
    path: "/scholarships",
  });

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <div className="mx-auto max-w-6xl px-4 py-8">
        <h1 className="text-2xl font-semibold tracking-tight">Scholarships in Zambia</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
          Explore scholarship categories for Grade 12 leavers, university students, and
          postgraduates. Sign up free to get job and opportunity alerts on WhatsApp while we
          expand our scholarship database.
        </p>
        <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {SCHOLARSHIP_HUBS.map((hub) => (
            <li key={hub.slug}>
              <Link
                href={`/scholarships/${hub.slug}`}
                className="block rounded-xl border p-4 transition-colors hover:underline"
                style={{ borderColor: "var(--line)" }}
              >
                <h2 className="text-sm font-semibold">{hub.title}</h2>
                <p className="mt-1 text-xs text-muted-foreground">{hub.description}</p>
              </Link>
            </li>
          ))}
        </ul>
      </div>
      <SeoConversionCta
        headline="Never miss an opportunity"
        subtext="While we build out scholarship listings, get AI-matched jobs and internships on WhatsApp — free."
      />
    </>
  );
}
