import { CONTACT_EMAIL } from "@/lib/contactEmail";
// Static markdown fallback for Refund Policy until legal_docs row exists.
export const VERSION = "1.0.0";
export const LAST_UPDATED = "2026-05-24";

export const REFUND_MARKDOWN = `# Refund Policy

**Last updated:** ${LAST_UPDATED} · **Version:** ${VERSION}

This Refund Policy applies to subscription fees paid to **Zed Apply** (ZedApply), a subsidiary of **Vergeo Group**, through **Lenco** and **DPO Pay**. See the full policy on this page when loaded from our database, or contact [${CONTACT_EMAIL}](mailto:${CONTACT_EMAIL}).

## Seven-day money-back guarantee

If you upgrade to a paid tier and **have not generated any AI documents** on your account, you may request a **full refund within 7 calendar days** of the charge.

Fees are **non-refundable** once AI documents (tailored CVs, cover letters, or similar) have been generated.

## How to request a refund

Email [${CONTACT_EMAIL}](mailto:${CONTACT_EMAIL}) or open **Bwana** chat and type **talk to human**, with your +260 phone number and charge date.

See also our [Terms of Service](/legal/terms) and [Privacy Policy](/legal/privacy).
`;
