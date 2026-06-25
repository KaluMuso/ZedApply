/** Build auth/invite URLs with consistent UTM tagging for share attribution. */

export type InviteUrlParams = {
  ref?: string | null;
  next?: string;
  utm_source: string;
  utm_medium?: string;
  utm_campaign?: string;
};

export function buildAuthInviteUrl({
  ref,
  next = "/matches",
  utm_source,
  utm_medium = "referral",
  utm_campaign,
}: InviteUrlParams): string {
  const origin =
    typeof window !== "undefined"
      ? window.location.origin
      : process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") || "https://www.zedapply.com";
  const url = new URL("/auth", origin);
  if (ref?.trim()) {
    url.searchParams.set("ref", ref.trim());
  }
  if (next) {
    url.searchParams.set("next", next);
  }
  url.searchParams.set("utm_source", utm_source);
  url.searchParams.set("utm_medium", utm_medium);
  if (utm_campaign) {
    url.searchParams.set("utm_campaign", utm_campaign);
  }
  return url.toString();
}

/** Append UTM params to an existing absolute or relative URL string. */
export function appendUtmParams(
  href: string,
  params: { utm_source: string; utm_medium?: string; utm_campaign?: string },
): string {
  const origin =
    typeof window !== "undefined"
      ? window.location.origin
      : process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") || "https://www.zedapply.com";
  const url = href.startsWith("http") ? new URL(href) : new URL(href, origin);
  url.searchParams.set("utm_source", params.utm_source);
  if (params.utm_medium) {
    url.searchParams.set("utm_medium", params.utm_medium);
  }
  if (params.utm_campaign) {
    url.searchParams.set("utm_campaign", params.utm_campaign);
  }
  return url.toString();
}
