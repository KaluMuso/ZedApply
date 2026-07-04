import { Skeleton } from "@/components/ui/skeleton";

/**
 * Card-shaped loading placeholder mirroring JobCard's layout: 40px
 * avatar, title + closing pill row, company line, and a skill-pill row.
 */
function JobCardSkeleton() {
  return (
    <div className="rounded-xl border border-border/80 bg-card p-5 sm:p-6">
      <div className="flex items-start gap-3">
        <Skeleton className="h-10 w-10 shrink-0 rounded-full" />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <Skeleton className="h-5 w-2/3 max-w-xs" />
            <Skeleton className="h-5 w-24 shrink-0 rounded-full" />
          </div>
          <Skeleton className="mt-2 h-4 w-1/2 max-w-[12rem]" />
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-1.5">
        <Skeleton className="h-5 w-16 rounded-full" />
        <Skeleton className="h-5 w-20 rounded-full" />
        <Skeleton className="h-5 w-14 rounded-full" />
      </div>
    </div>
  );
}

export function JobListSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="space-y-4" aria-hidden>
      {Array.from({ length: count }).map((_, i) => (
        <JobCardSkeleton key={i} />
      ))}
    </div>
  );
}
