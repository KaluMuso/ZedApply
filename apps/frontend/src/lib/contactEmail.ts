/**
 * Public contact inbox shown in the footer and legal pages.
 * Set NEXT_PUBLIC_CONTACT_EMAIL in the deploy environment; the fallback is the
 * public support role address.
 */
export const CONTACT_EMAIL: string =
  process.env.NEXT_PUBLIC_CONTACT_EMAIL || "support@zedapply.com";
