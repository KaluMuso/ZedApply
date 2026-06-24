import { ImageResponse } from "next/og";
import {
  buildJobOgImageElement,
  buildMatchOgImageElement,
  buildSiteOgImageElement,
  normalizeOgJobCard,
  normalizeOgMatchCard,
  OG_IMAGE_SIZE,
} from "@/lib/og-image-builder";

export const runtime = "edge";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

async function fetchJobLite(id: string) {
  try {
    const res = await fetch(`${API_BASE}/jobs/${encodeURIComponent(id)}`, {
      next: { revalidate: 3600 },
    });
    if (!res.ok) return null;
    return (await res.json()) as {
      title?: string | null;
      company?: string | null;
      location?: string | null;
    };
  } catch {
    return null;
  }
}

async function fetchMatchCard(token: string) {
  try {
    const res = await fetch(`${API_BASE}/match-cards/${encodeURIComponent(token)}`, {
      next: { revalidate: 60 },
    });
    if (!res.ok) return null;
    return (await res.json()) as {
      title?: string | null;
      company?: string | null;
      location?: string | null;
      score?: number | null;
      top_matched_skills?: string[] | null;
    };
  } catch {
    return null;
  }
}

/**
 * Dynamic OG image endpoint for share previews and external tools.
 * Usage: `/api/og?jobId=<uuid>`, `/api/og?matchToken=<token>`, or `/api/og`.
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const jobId = params.get("jobId")?.trim();
  const matchToken = params.get("matchToken")?.trim();

  const element = matchToken
    ? buildMatchOgImageElement(normalizeOgMatchCard(await fetchMatchCard(matchToken)))
    : jobId
      ? buildJobOgImageElement(normalizeOgJobCard(await fetchJobLite(jobId)))
      : buildSiteOgImageElement();

  return new ImageResponse(element, { ...OG_IMAGE_SIZE });
}
