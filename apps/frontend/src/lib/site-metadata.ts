import type { Metadata } from "next";

/** Canonical production origin for metadataBase, OG URLs, and sitemap. */
export const SITE_URL = "https://www.zedapply.com";

/** Browser tab suffix and OG site name (e.g. "Pricing - Zed Apply"). */
export const SITE_NAME = "Zed Apply";

export const SITE_DEFAULT_TITLE =
  "Zed Apply — AI Job Matching for Zambian Professionals";

export const SITE_DEFAULT_DESCRIPTION =
  "Find your next role in Zambia. AI-powered matching against your CV, WhatsApp digests, and zero spam. Free to start.";

export const SITE_OG_DESCRIPTION =
  "Zambian jobs from many sources in one feed, scored against your CV. Tailored CVs and WhatsApp delivery.";

const SITE_KEYWORDS = [
  "jobs Zambia",
  "Lusaka jobs",
  "Zambian careers",
  "jobs in Zambia",
  "AI job matching",
  "CV matching",
] as const;

const googleVerification = process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION;

/** Default OG image (edge-generated). */
export const SITE_OG_IMAGE_PATH = "/api/og";

/** Site-wide defaults merged into the root layout `metadata` export. */
export const siteDefaultMetadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: SITE_DEFAULT_TITLE,
    template: `%s - ${SITE_NAME}`,
  },
  description: SITE_DEFAULT_DESCRIPTION,
  keywords: [...SITE_KEYWORDS],
  authors: [{ name: "Zed Apply", url: SITE_URL }],
  creator: "Vergeo Group",
  publisher: "Zed Apply",
  manifest: "/manifest.json",
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: SITE_NAME,
  },
  openGraph: {
    type: "website",
    locale: "en_ZM",
    url: SITE_URL,
    siteName: SITE_NAME,
    title: SITE_DEFAULT_TITLE,
    description: SITE_OG_DESCRIPTION,
    images: [
      {
        url: SITE_OG_IMAGE_PATH,
        width: 1200,
        height: 630,
        alt: SITE_NAME,
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_DEFAULT_TITLE,
    description:
      "Find your next role in Zambia. AI matches against your CV.",
    images: [SITE_OG_IMAGE_PATH],
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-snippet": -1,
      "max-image-preview": "large",
      "max-video-preview": -1,
    },
  },
  ...(googleVerification
    ? { verification: { google: googleVerification } }
    : {}),
  // Do not set a global canonical here — it merged into child routes and
  // pointed /jobs, /pricing, etc. at the homepage. Each route sets its own
  // via pageMetadata({ path }) or generateMetadata.
  other: {
    "mobile-web-app-capable": "yes",
  },
  icons: {
    icon: [
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180" }],
  },
};

type PageMetaInput = {
  title: string;
  description: string;
  /** Route path for canonical + OG url, e.g. "/jobs". Omit on dynamic routes using generateMetadata. */
  path?: string;
};

/** Build absolute canonical URL from a site path (always under SITE_URL). */
export function buildCanonicalUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  const clean =
    normalized === "/" ? normalized : normalized.replace(/\/$/, "");
  return `${SITE_URL}${clean}`;
}

/** Per-route metadata — `title` becomes "{title} - Zed Apply" via the root template. */
export function pageMetadata({
  title,
  description,
  path,
}: PageMetaInput): Metadata {
  const ogTitle = `${title} - ${SITE_NAME}`;
  const canonical = path ? buildCanonicalUrl(path) : undefined;
  return {
    title,
    description,
    ...(canonical ? { alternates: { canonical } } : {}),
    openGraph: {
      title: ogTitle,
      description,
      type: "website",
      ...(canonical ? { url: canonical } : {}),
      images: [{ url: SITE_OG_IMAGE_PATH, width: 1200, height: 630 }],
    },
    twitter: {
      card: "summary_large_image",
      title: ogTitle,
      description,
      images: [SITE_OG_IMAGE_PATH],
    },
  };
}

/** Absolute URL for per-job dynamic OG cards. */
export function jobOgImageUrl(jobId: string): string {
  return `${SITE_URL}/api/og?jobId=${encodeURIComponent(jobId)}`;
}

/** Absolute URL for shared match-card OG previews. */
export function matchOgImageUrl(token: string): string {
  return `${SITE_URL}/api/og?matchToken=${encodeURIComponent(token)}`;
}

type LegalPageMetaInput = PageMetaInput & {
  modifiedTime: string;
  version: string;
};

/** Legal/article pages — merges default OG image with article modified time. */
export function legalPageMetadata({
  title,
  description,
  path,
  modifiedTime,
  version,
}: LegalPageMetaInput): Metadata {
  const base = pageMetadata({ title, description, path });
  return {
    ...base,
    openGraph: {
      ...base.openGraph,
      type: "article",
      modifiedTime,
    },
    other: {
      "article:modified_time": modifiedTime,
      "document:version": version,
    },
  };
}
