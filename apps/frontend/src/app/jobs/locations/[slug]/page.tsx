import { permanentRedirect } from "next/navigation";
import { getLocationLanding } from "@/lib/seo-landing-pages";

// Legacy hub variant (System A) consolidated 2026-07-04. The canonical city
// hubs live at /jobs/location/* (singular), whose data source now covers the
// full 16-city registry, so every old plural slug resolves.
export default function LegacyLocationHubPage({
  params,
}: {
  params: { slug: string };
}) {
  const target = getLocationLanding(params.slug)
    ? `/jobs/location/${params.slug}`
    : "/jobs";
  permanentRedirect(target);
}
