import type { ReactNode } from "react";
import {
  buildBreadcrumbJsonLd,
  buildCollectionPageJsonLd,
  buildFaqJsonLd,
  defaultHubFaqs,
} from "@/lib/seo/jsonld";
import { hubPath, type SeoHub } from "@/lib/seo/registry";
import type { SeoBreadcrumbItem } from "@/lib/seo/types";
import { SeoBreadcrumbs, SeoFaqSection } from "./SeoFaqSection";
import { SeoHubLinks } from "./SeoHubLinks";
import { SeoLeadCapture } from "./SeoLeadCapture";

interface SeoHubShellProps {
  hub: SeoHub;
  children: ReactNode;
  breadcrumbs?: SeoBreadcrumbItem[];
}

function defaultBreadcrumbs(hub: SeoHub): SeoBreadcrumbItem[] {
  const items: SeoBreadcrumbItem[] = [{ name: "Home", path: "/" }];

  switch (hub.kind) {
    case "location":
      items.push({ name: "Jobs", path: "/jobs" });
      items.push({ name: hub.title, path: hubPath(hub) });
      break;
    case "industry":
      items.push({ name: "Jobs", path: "/jobs" });
      items.push({ name: hub.title, path: hubPath(hub) });
      break;
    case "experience":
      items.push({ name: "Jobs", path: "/jobs" });
      items.push({ name: hub.title, path: hubPath(hub) });
      break;
    case "combo":
      items.push({ name: "Explore", path: "/jobs" });
      items.push({ name: hub.title, path: hubPath(hub) });
      break;
    case "opportunity":
    case "intelligence":
      items.push({ name: "Opportunities", path: "/opportunities/jobs" });
      items.push({ name: hub.title, path: hubPath(hub) });
      break;
  }

  return items;
}

export function SeoHubShell({
  hub,
  children,
  breadcrumbs,
}: SeoHubShellProps) {
  const crumbs = breadcrumbs ?? defaultBreadcrumbs(hub);
  const path = hubPath(hub);
  const faqs = defaultHubFaqs(hub.title);
  const jsonLd = [
    buildCollectionPageJsonLd({
      name: hub.title,
      description: hub.description,
      path,
    }),
    buildBreadcrumbJsonLd(crumbs),
    buildFaqJsonLd(faqs),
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
