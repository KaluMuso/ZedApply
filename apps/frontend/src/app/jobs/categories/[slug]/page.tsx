import { permanentRedirect } from "next/navigation";
import { getNationwideHub } from "@/lib/seo/nationwide";

// Legacy hub variant (System A) consolidated 2026-07-04. Every slug this
// route ever built exists verbatim in NATIONWIDE_HUBS, so previously-shared
// /jobs/categories/* links land on the canonical /jobs/zambia/* hub.
export default function LegacyCategoryHubPage({
  params,
}: {
  params: { slug: string };
}) {
  const target = getNationwideHub(params.slug)
    ? `/jobs/zambia/${params.slug}`
    : "/jobs";
  permanentRedirect(target);
}
