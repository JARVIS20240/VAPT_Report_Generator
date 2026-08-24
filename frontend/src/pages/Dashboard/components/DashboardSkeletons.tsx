export function SeverityDistributionSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs animate-pulse">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="space-y-1.5">
          <div className="h-5 w-56 rounded-md bg-slate-200" />
          <div className="h-3 w-48 rounded-md bg-slate-200/70" />
        </div>
        <div className="flex items-baseline gap-1.5">
          <div className="h-6 w-8 rounded-md bg-slate-200" />
          <div className="h-3 w-20 rounded-md bg-slate-200/70" />
        </div>
      </div>

      {/* Chart Bars Area */}
      <div className="mt-4 flex h-56 w-full items-end justify-center gap-6 px-8 pb-4">
        <div className="h-28 w-12 rounded-t-md bg-slate-200" />
        <div className="h-40 w-12 rounded-t-md bg-slate-200" />
        <div className="h-32 w-12 rounded-t-md bg-slate-200" />
        <div className="h-16 w-12 rounded-t-md bg-slate-200" />
        <div className="h-12 w-12 rounded-t-md bg-slate-200" />
      </div>

      {/* Severity pill cards row */}
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5 border-t border-slate-100 pt-4">
        {Array.from({ length: 5 }).map((_, i) => (
          <div
            key={i}
            className="flex flex-col items-center justify-center rounded-lg bg-slate-50 p-2.5 space-y-1.5 border border-slate-100"
          >
            <div className="h-3 w-12 rounded-md bg-slate-200" />
            <div className="h-4 w-6 rounded-md bg-slate-200" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function CardListSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col h-full animate-pulse">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2">
          <div className="h-5 w-5 rounded-md bg-slate-200" />
          <div className="h-5 w-36 rounded-md bg-slate-200" />
        </div>
        <div className="h-5 w-14 rounded-full bg-slate-200" />
      </div>

      {/* List items */}
      <div className="mt-4 flex-1 space-y-3.5">
        {Array.from({ length: 3 }).map((_, idx) => (
          <div
            key={idx}
            className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0"
          >
            <div className="space-y-1.5 flex-1 pr-4">
              <div className="h-4 w-3/4 rounded-sm bg-slate-200" />
              <div className="h-3 w-1/2 rounded-sm bg-slate-200/70" />
            </div>
            <div className="h-4 w-12 rounded-sm bg-slate-200" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function RecentActivitySkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col animate-pulse">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2">
          <div className="h-5 w-5 rounded-md bg-slate-200" />
          <div className="h-5 w-32 rounded-md bg-slate-200" />
        </div>
        <div className="h-3 w-20 rounded-md bg-slate-200/70" />
      </div>

      {/* Activity rows */}
      <div className="mt-4 space-y-3">
        {Array.from({ length: 3 }).map((_, idx) => (
          <div
            key={idx}
            className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0"
          >
            <div className="flex items-center gap-3 flex-1">
              <div className="h-4 w-12 rounded-full bg-slate-200" />
              <div className="h-4 w-2/3 rounded-sm bg-slate-200" />
            </div>
            <div className="h-3 w-16 rounded-sm bg-slate-200" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function TableCardSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col animate-pulse">
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="h-5 w-44 rounded-md bg-slate-200" />
        <div className="h-4 w-12 rounded-md bg-slate-200" />
      </div>
      <div className="mt-4 space-y-3">
        {Array.from({ length: 4 }).map((_, idx) => (
          <div
            key={idx}
            className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0"
          >
            <div className="h-4 w-1/3 rounded-sm bg-slate-200" />
            <div className="h-4 w-16 rounded-sm bg-slate-200" />
            <div className="h-4 w-12 rounded-sm bg-slate-200" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function StatCardSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs animate-pulse">
      <div className="flex items-center justify-between">
        <div className="space-y-2">
          <div className="h-3.5 w-24 rounded-md bg-slate-200" />
          <div className="h-8 w-16 rounded-md bg-slate-200" />
        </div>
        <div className="h-10 w-10 rounded-xl bg-slate-200" />
      </div>
    </div>
  );
}
