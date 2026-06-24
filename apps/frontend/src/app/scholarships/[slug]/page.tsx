import type { Metadata } from "next";
import { notFound } from "next/navigation";
import Link from "next/link";
import { SeoConversionCta } from "@/components/seo/SeoConversionCta";
import {
  getScholarshipHub,
  SCHOLARSHIP_HUBS,
} from "@/lib/seo/scholarships";
import {
  buildBreadcrumbJsonLd,
  buildCollectionPageJsonLd,
  buildFaqJsonLd,
} from "@/lib/seo-jsonld";
import { pageMetadata } from "@/lib/site-metadata";

export const revalidate = 3600;

interface Props {
  params: { slug: string };
}

export function generateStaticParams() {
  return SCHOLARSHIP_HUBS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getScholarshipHub(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Scholarships", description: "Scholarships in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/scholarships/${hub.slug}`,
  });
}

export default function ScholarshipHubPage({ params }: Props) {
  const hub = getScholarshipHub(params.slug);
  if (!hub) notFound();

  const path = `/scholarships/${hub.slug}`;
  const faqs = [
    {
      question: `Where can I find ${hub.title.toLowerCase()}?`,
      answer:
        "ZedApply is expanding scholarship coverage. Browse related job and internship listings, and sign up for WhatsApp alerts to hear about new funding opportunities.",
    },
    {
      question: "Are scholarship listings free to browse?",
      answer: "Yes. ZedApply is free to start. Create an account to get personalised alerts.",
    },
  ];

  const jsonLd = [
    buildCollectionPageJsonLd({ name: hub.title, description: hub.description, path }),
    buildBreadcrumbJsonLd([
      { name: "Home", path: "/" },
      { name: "Scholarships", path: "/scholarships" },
      { name: hub.title, path },
    ]),
    buildFaqJsonLd(faqs),
  ];

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <div className="mx-auto max-w-6xl px-4 py-8">
        <nav aria-label="Breadcrumb" className="mb-4 text-xs text-muted-foreground">
          <Link href="/scholarships" className="hover:underline">
            Scholarships
          </Link>
          <span aria-hidden> / </span>
          <span aria-current="page">{hub.title}</span>
        </nav>
        <h1 className="text-2xl font-semibold tracking-tight">{hub.title}</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">{hub.description}</p>
        <div className="mt-6 rounded-xl border p-4" style={{ borderColor: "var(--line)" }}>
          <p className="text-sm text-muted-foreground">
            Scholarship listings are coming soon. In the meantime, explore{" "}
            <Link href="/internships" className="underline">
              internships
            </Link>{" "}
            and{" "}
            <Link href="/jobs" className="underline">
              jobs
            </Link>{" "}
            — many employers offer study sponsorship alongside roles.
          </p>
        </div>
        <section className="mt-8" aria-label="FAQ">
          <h2 className="text-lg font-semibold">FAQ</h2>
          <dl className="mt-4 space-y-4">
            {faqs.map((faq) => (
              <div key={faq.question}>
                <dt className="text-sm font-medium">{faq.question}</dt>
                <dd className="mt-1 text-sm text-muted-foreground">{faq.answer}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
      <SeoConversionCta />
    </>
  );
}
