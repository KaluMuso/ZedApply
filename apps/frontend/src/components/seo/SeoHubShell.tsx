import type { ReactNode } from "react";
import {
  buildBreadcrumbJsonLd,
  buildCollectionPageJsonLd,
  buildFaqJsonLd,
  hubFaqContent,
  type BreadcrumbItem,
} from "@/lib/seo-jsonld";
import { SeoConversionCta } from "./SeoConversionCta";
import { SeoInternalLinks } from "./SeoInternalLinks";

interface SeoHubShellProps {
  title: string;
  description: string;
  path: string;
  breadcrumbs: BreadcrumbItem[];
  locationSlug?: string;
  industrySlug?: string;
  children: ReactNode;
  showFaq?: boolean;
}

/** Shared layout for programmatic SEO hub pages. */
export function SeoHubShell({
  title,
  description,
  path,
  breadcrumbs,
  locationSlug,
  industrySlug,
  children,
  showFaq = true,
}: SeoHubShellProps) {
  const faqs = hubFaqContent(title);
  const jsonLd = [
    buildCollectionPageJsonLd({ name: title, description, path }),
    buildBreadcrumbJsonLd(breadcrumbs),
    ...(showFaq ? [buildFaqJsonLd(faqs)] : []),
  ];

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <div className="mx-auto max-w-6xl px-4 pt-6">
        <nav aria-label="Breadcrumb" className="mb-4 text-xs text-muted-foreground">
          <ol className="flex flex-wrap items-center gap-1">
            {breadcrumbs.map((crumb, i) => (
              <li key={crumb.path} className="flex items-center gap-1">
                {i > 0 && <span aria-hidden>/</span>}
                {i < breadcrumbs.length - 1 ? (
                  <a href={crumb.path} className="hover:underline">
                    {crumb.name}
                  </a>
                ) : (
                  <span aria-current="page">{crumb.name}</span>
                )}
              </li>
            ))}
          </ol>
        </nav>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">{description}</p>
      </div>
      {children}
      <SeoConversionCta />
      <SeoInternalLinks
        locationSlug={locationSlug}
        industrySlug={industrySlug}
      />
      {showFaq && (
        <section className="mx-auto max-w-6xl px-4 pb-12" aria-label="FAQ">
          <h2 className="text-lg font-semibold">Frequently asked questions</h2>
          <dl className="mt-4 space-y-4">
            {faqs.map((faq) => (
              <div key={faq.question}>
                <dt className="text-sm font-medium">{faq.question}</dt>
                <dd className="mt-1 text-sm text-muted-foreground">{faq.answer}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
    </>
  );
}
