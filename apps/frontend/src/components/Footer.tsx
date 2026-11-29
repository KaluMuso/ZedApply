"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "@/components/ui/Logo";
import { CONTACT_EMAIL } from "@/lib/contactEmail";
import { useAuth } from "@/lib/auth";
import { showMobileAppShell } from "@/lib/mobile-nav";

const columns = [
  {
    title: "Product",
    links: [
      { label: "Job Matching", href: "/jobs" },
      { label: "Internships", href: "/internships" },
      { label: "Companies", href: "/companies" },
      { label: "Tenders", href: "/tenders" },
      { label: "CV Analysis", href: "/profile" },
      { label: "Pricing", href: "/pricing" },
      { label: "WhatsApp Alerts", href: "/auth" },
    ],
  },
  {
    title: "Explore",
    links: [
      { label: "Jobs in Lusaka", href: "/jobs/location/lusaka" },
      { label: "NGO Jobs Zambia", href: "/jobs/zambia/ngo-jobs-zambia" },
      { label: "Mining Jobs Zambia", href: "/jobs/zambia/mining-jobs-zambia" },
      { label: "Graduate Jobs", href: "/jobs/zambia/graduate-jobs-zambia" },
      { label: "Jobs Closing Soon", href: "/opportunities/closing-this-week" },
      { label: "Scholarships", href: "/scholarships" },
    ],
  },
  {
    title: "Company",
    links: [
      { label: "About", href: "/about" },
      { label: "Contact", href: "/contact" },
      { label: "For employers", href: "/employer" },
      { label: "Security", href: "/security" },
    ],
  },
  {
    title: "Legal",
    links: [
      { label: "Terms of Service", href: "/legal/terms" },
      { label: "Privacy Policy", href: "/legal/privacy" },
      { label: "Refund Policy", href: "/legal/refund" },
      { label: "Cookie Policy", href: "/legal/cookies" },
    ],
  },
];

export function Footer() {
  const pathname = usePathname();
  const { isAuthenticated } = useAuth();
  if (showMobileAppShell(pathname, isAuthenticated)) {
    return null;
  }

  return (
    <footer className="border-t border-border dark:border-border-dark">
      <div className="max-w-[1280px] mx-auto px-6 py-12 md:py-16">
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-10 md:gap-8">
          {/* Brand column */}
          <div>
            <Logo size={24} />
            <p className="mt-4 max-w-[260px] text-sm leading-relaxed text-ink-muted dark:text-ink-dark-muted">
              AI-powered job matching for Zambian professionals. Upload your CV,
              get scored matches, receive alerts on WhatsApp.
            </p>
            <div className="mt-4 inline-flex items-center gap-2 rounded-full bg-success-500 px-3 py-1.5 font-mono text-xs text-white">
              <span className="h-2 w-2 animate-pulse rounded-full bg-white" />
              Built in Zambia
            </div>
          </div>

          {/* Link columns */}
          {columns.map((col) => (
            <div key={col.title}>
              <p className="eyebrow mb-4 m-0 text-ink-muted dark:text-ink-dark-muted">
                {col.title}
              </p>
              <ul className="space-y-2.5">
                {col.links.map((link) => (
                  <li key={link.label}>
                    <Link
                      href={link.href}
                      className="text-sm text-ink-2 transition-colors hover:text-ink hover:underline dark:hover:text-ink-dark"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        {/* Bottom bar */}
        <div className="mt-12 flex flex-col items-center justify-between gap-3 border-t border-border pt-6 sm:flex-row dark:border-border-dark">
          <p className="font-mono text-xs text-ink-muted dark:text-ink-dark-muted">
            ZED APPLY &middot; VERGEO &middot; LUSAKA &middot; 2026
          </p>
          <p className="text-xs">
            <a
              href={`mailto:${CONTACT_EMAIL}`}
              className="text-ink-muted transition-colors hover:text-ink hover:underline dark:text-ink-dark-muted dark:hover:text-ink-dark"
            >
              {CONTACT_EMAIL}
            </a>
          </p>
        </div>
      </div>
    </footer>
  );
}
