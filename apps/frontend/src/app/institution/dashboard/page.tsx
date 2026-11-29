import { permanentRedirect } from "next/navigation";

/**
 * Legacy route. The canonical institution dashboard lives at
 * /institutions/dashboard (stats, CSV import, onboarding).
 */
export default function LegacyInstitutionDashboardPage(): never {
  permanentRedirect("/institutions/dashboard");
}
