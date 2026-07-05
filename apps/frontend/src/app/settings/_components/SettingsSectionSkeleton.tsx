import { Skeleton } from "@/components/ui/skeleton";

/**
 * Placeholder shown while a settings section loads its data. Mimics the
 * section header + a stack of labelled form fields so the layout doesn't
 * jump when the real content swaps in.
 */
export function SettingsSectionSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-6" role="status" aria-label="Loading">
      <div className="space-y-2">
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-4 w-64" />
      </div>
      <div className="space-y-4">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="space-y-2">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-10 w-full max-w-md" />
          </div>
        ))}
      </div>
    </div>
  );
}
