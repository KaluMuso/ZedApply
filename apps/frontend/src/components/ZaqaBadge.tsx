import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/**
 * "ZAQA required" ribbon for jobs/tenders that need a Zambia Qualifications
 * Authority certificate (common for foreign-earned qualifications and
 * regulated professions). Renders nothing when not required, so callers can
 * drop it in unconditionally. Amber tone matches JobCard's attention pills.
 */
export function ZaqaBadge({
  required,
  className,
}: {
  required?: boolean | null;
  className?: string;
}) {
  if (!required) return null;
  return (
    <Badge
      variant="outline"
      className={cn(
        "shrink-0 gap-1 border font-medium",
        "text-amber-600 border-amber-500/30 bg-amber-500/10 dark:text-amber-400",
        className,
      )}
      title="This opportunity requires a ZAQA (Zambia Qualifications Authority) certificate"
    >
      ZAQA required
    </Badge>
  );
}
