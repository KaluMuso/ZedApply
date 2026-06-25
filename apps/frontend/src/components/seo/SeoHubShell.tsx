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
      <SeoBreadcrumbs items={crumbs} />
      <div className="mx-auto max-w-6xl px-4 pt-4">
        <h1 className="text-2xl font-semibold tracking-tight">{hub.title}</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
          {hub.description}
        </p>
      </div>
      {children}
      <SeoLeadCapture hubTitle={hub.title} />
      <SeoFaqSection items={faqs} />
      <SeoHubLinks currentHub={hub} path={path} />
    </>
  );
}
