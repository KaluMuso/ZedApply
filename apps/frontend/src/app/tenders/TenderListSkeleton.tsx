export function TenderListSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid gap-3" aria-hidden>
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="rounded-xl border bg-card p-5 sm:p-6 space-y-3 animate-pulse"
        >
          <div className="flex justify-between gap-3">
            <div className="flex-1 space-y-2">
              <div className="h-5 bg-muted rounded w-3/4 max-w-md" />
              <div className="h-4 bg-muted rounded w-1/2 max-w-xs" />
            </div>
            <div className="h-6 w-24 bg-muted rounded-full shrink-0" />
          </div>
          <div className="flex gap-2">
            <div className="h-5 w-20 bg-muted rounded-md" />
            <div className="h-5 w-16 bg-muted rounded-md" />
            <div className="h-5 w-24 bg-muted rounded-md" />
          </div>
        </div>
      ))}
    </div>
  );
}
