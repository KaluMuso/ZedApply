import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import type { TenderPublicPreview } from "@/lib/tenders-api";
import { buildCanonicalUrl, SITE_NAME, SITE_OG_IMAGE_PATH } from "@/lib/site-metadata";
import TenderDetailClient from "./TenderDetailClient";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface PageParams {
  params: { id: string };
}

async function fetchTenderPublic(id: string): Promise<TenderPublicPreview | null> {
  try {
    const res = await fetch(`${API_BASE}/tenders/${encodeURIComponent(id)}/public`, {
      next: { revalidate: 3600 },
    });
    if (res.status === 404) return null;
    if (!res.ok) return null;
    return (await res.json()) as TenderPublicPreview;
  } catch {
    return null;
  }
}

function tenderMetaDescription(tender: TenderPublicPreview): string {
  const parts = [
    tender.title,
    tender.procuring_entity,
    tender.province,
    tender.category,
    "Government tender on ZedApply",
  ].filter(Boolean);
  return parts.join(" · ").slice(0, 160);
}

export async function generateMetadata({ params }: PageParams): Promise<Metadata> {
  const tender = await fetchTenderPublic(params.id);
  if (!tender) {
    return {
      title: "Tender not found",
      robots: { index: false, follow: false },
    };
  }

  const pageTitle = `${tender.title} — ${tender.procuring_entity}`;
  const description =
    tender.description?.slice(0, 160) || tenderMetaDescription(tender);
  const url = buildCanonicalUrl(`/tenders/${tender.id}`);

  return {
    title: pageTitle,
    description,
    alternates: { canonical: url },
    openGraph: {
      type: "article",
      url,
      title: `${pageTitle} - ${SITE_NAME}`,
      description,
      siteName: SITE_NAME,
      images: [{ url: SITE_OG_IMAGE_PATH, width: 1200, height: 630 }],
    },
    twitter: {
      card: "summary_large_image",
      title: pageTitle,
      description,
      images: [SITE_OG_IMAGE_PATH],
    },
  };
}

export const revalidate = 3600;

export default async function TenderDetailPage({ params }: PageParams) {
  const initialPublic = await fetchTenderPublic(params.id);
  if (!initialPublic) {
    notFound();
  }

  return (
    <Suspense fallback={null}>
      <TenderDetailClient tenderId={params.id} initialPublic={initialPublic} />
    </Suspense>
  );
}
