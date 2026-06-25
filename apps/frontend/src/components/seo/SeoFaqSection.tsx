import Link from "next/link";
import type { SeoBreadcrumbItem, SeoFaqItem } from "@/lib/seo/types";

interface SeoFaqSectionProps {
  items: SeoFaqItem[];
}

export function SeoFaqSection({ items }: SeoFaqSectionProps) {
  if (items.length === 0) return null;

  return (
    <section className="mx-auto max-w-6xl px-4 py-8" aria-label="Frequently asked questions">
      <h2 className="text-lg font-semibold tracking-tight">Frequently asked questions</h2>
      <dl className="mt-4 space-y-4">
        {items.map((item) => (
          <div
            key={item.question}
            className="rounded-xl border p-4"
            style={{ borderColor: "var(--line)", background: "var(--surface)" }}
          >
            <dt className="font-medium text-foreground">{item.question}</dt>
            <dd className="mt-2 text-sm text-muted-foreground">{item.answer}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

interface SeoBreadcrumbsProps {
  items: SeoBreadcrumbItem[];
}

export function SeoBreadcrumbs({ items }: SeoBreadcrumbsProps) {
  return (
    <nav aria-label="Breadcrumb" className="mx-auto max-w-6xl px-4 pt-6">
      <ol className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        {items.map((item, index) => {
          const isLast = index === items.length - 1;
          return (
            <li key={item.path} className="flex items-center gap-2">
              {index > 0 ? <span aria-hidden="true">/</span> : null}
              {isLast ? (
                <span aria-current="page" className="text-foreground">
                  {item.name}
                </span>
              ) : (
                <Link href={item.path} className="hover:underline">
                  {item.name}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
