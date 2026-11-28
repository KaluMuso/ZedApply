import type { ReactElement } from "react";

/** Open Graph / Twitter card dimensions (1.91:1). */
export const OG_IMAGE_SIZE = { width: 1200, height: 630 } as const;

export type OgJobCardInput = {
  title: string;
  company: string;
  location: string;
};

const DEFAULT_JOB_CARD: OgJobCardInput = {
  title: "Open role on ZedApply",
  company: "ZedApply",
  location: "Zambia",
};

/** Normalise API/nullable job fields into OG card copy. */
export function normalizeOgJobCard(job: {
  title?: string | null;
  company?: string | null;
  location?: string | null;
} | null | undefined): OgJobCardInput {
  if (!job?.title?.trim()) {
    return DEFAULT_JOB_CARD;
  }
  return {
    title: job.title.trim(),
    company: job.company?.trim() || "ZedApply",
    location: job.location?.trim() || "Zambia",
  };
}

export type OgMatchCardInput = {
  title: string;
  company: string | null;
  location: string | null;
  score: number;
  topSkills: string[];
};

const DEFAULT_MATCH_CARD: OgMatchCardInput = {
  title: "Job match on ZedApply",
  company: null,
  location: "Zambia",
  score: 0,
  topSkills: [],
};

/** Normalise public match-card API fields into OG card copy. */
export function normalizeOgMatchCard(card: {
  title?: string | null;
  company?: string | null;
  location?: string | null;
  score?: number | null;
  top_matched_skills?: string[] | null;
} | null | undefined): OgMatchCardInput {
  if (!card?.title?.trim()) {
    return DEFAULT_MATCH_CARD;
  }
  return {
    title: card.title.trim(),
    company: card.company?.trim() || null,
    location: card.location?.trim() || "Zambia",
    score: typeof card.score === "number" ? card.score : 0,
    topSkills: (card.top_matched_skills ?? []).slice(0, 3),
  };
}

/**
 * JSX tree for `next/og` ImageResponse — shared by file-based
 * `opengraph-image.tsx` and `/api/og?jobId=…`.
 */
export function buildJobOgImageElement(card: OgJobCardInput): ReactElement {
  const { title, company, location } = card;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        background:
          "linear-gradient(135deg, #052e1c 0%, #0a3f26 45%, #0f5132 80%, #944f1d 130%)",
        padding: 72,
        color: "#faf7f2",
        fontFamily: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 14,
          fontSize: 28,
          letterSpacing: "0.04em",
          textTransform: "uppercase",
          color: "rgba(255,255,255,0.78)",
        }}
      >
        <div
          style={{
            display: "flex",
            width: 14,
            height: 14,
            borderRadius: 999,
            background: "#2faa6e",
          }}
        />
        ZedApply
      </div>

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 20,
          maxWidth: 1000,
        }}
      >
        <div
          style={{
            fontSize: 72,
            fontWeight: 800,
            lineHeight: 1.05,
            letterSpacing: "-0.02em",
            color: "#ffffff",
          }}
        >
          {title}
        </div>
        <div
          style={{
            fontSize: 34,
            lineHeight: 1.25,
            color: "rgba(255,255,255,0.86)",
          }}
        >
          {/* Single string child: Satori rejects a div with >1 child unless it
              declares display:flex, which silently produced an empty PNG. */}
          {`${company} · ${location}`}
        </div>
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          fontSize: 22,
          color: "rgba(255,255,255,0.7)",
        }}
      >
        <div style={{ display: "flex" }}>
          AI matching · Tailored CVs · WhatsApp delivery
        </div>
        <div style={{ display: "flex" }}>zedapply.com</div>
      </div>
    </div>
  );
}

/** Match share card for `/m/[token]` WhatsApp / social previews. */
export function buildMatchOgImageElement(card: OgMatchCardInput): ReactElement {
  const subtitle = [card.company, card.location].filter(Boolean).join(" · ");

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        background:
          "linear-gradient(135deg, #3d2414 0%, #6b3a1f 35%, #c46b3d 85%, #f4c9a8 140%)",
        padding: 72,
        color: "#faf7f2",
        fontFamily: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 14,
          fontSize: 28,
          letterSpacing: "0.04em",
          textTransform: "uppercase",
          color: "rgba(255,255,255,0.82)",
        }}
      >
        <div
          style={{
            display: "flex",
            width: 14,
            height: 14,
            borderRadius: 999,
            background: "#f4c9a8",
          }}
        />
        ZedApply match
      </div>

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 24,
          maxWidth: 980,
        }}
      >
        <div
          style={{
            fontSize: 64,
            fontWeight: 800,
            lineHeight: 1.05,
            letterSpacing: "-0.02em",
            color: "#ffffff",
          }}
        >
          {card.title}
        </div>
        {subtitle ? (
          <div
            style={{
              fontSize: 32,
              lineHeight: 1.25,
              color: "rgba(255,255,255,0.88)",
            }}
          >
            {subtitle}
          </div>
        ) : null}
        <div style={{ display: "flex", alignItems: "baseline", gap: 16 }}>
          <div
            style={{
              fontSize: 96,
              fontWeight: 800,
              lineHeight: 1,
              color: "#fff7ed",
            }}
          >
            {/* Single string child — see the job-card note: multi-child divs
                without display:flex crash Satori and yield an empty image. */}
            {`${Math.round(card.score)}%`}
          </div>
          <div style={{ display: "flex", fontSize: 28, color: "rgba(255,255,255,0.78)" }}>
            match score
          </div>
        </div>
        {card.topSkills.length > 0 ? (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
            {card.topSkills.map((skill) => (
              <div
                key={skill}
                style={{
                  display: "flex",
                  padding: "10px 18px",
                  borderRadius: 999,
                  background: "rgba(255,255,255,0.16)",
                  fontSize: 24,
                  color: "#ffffff",
                }}
              >
                {skill}
              </div>
            ))}
          </div>
        ) : null}
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          fontSize: 22,
          color: "rgba(255,255,255,0.72)",
        }}
      >
        <div style={{ display: "flex" }}>Get matches like this for your CV</div>
        <div style={{ display: "flex" }}>zedapply.com</div>
      </div>
    </div>
  );
}

/** Site-wide default OG card (homepage, static pages). */
export function buildSiteOgImageElement(): ReactElement {
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        alignItems: "flex-start",
        justifyContent: "center",
        background:
          "linear-gradient(135deg, #052e16 0%, #166534 45%, #15803d 100%)",
        padding: 64,
        fontFamily: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 20,
          maxWidth: 900,
        }}
      >
        <div
          style={{
            fontSize: 72,
            fontWeight: 800,
            color: "white",
            lineHeight: 1.1,
          }}
        >
          ZedApply
        </div>
        <div
          style={{
            fontSize: 36,
            color: "rgba(255,255,255,0.92)",
            lineHeight: 1.3,
          }}
        >
          AI job matching in Zambia — results on WhatsApp
        </div>
      </div>
    </div>
  );
}
