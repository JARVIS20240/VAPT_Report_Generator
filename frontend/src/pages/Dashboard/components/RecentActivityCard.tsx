import { Activity, Clock } from "lucide-react";
import type { RecentActivityItem } from "@/lib/types";

interface RecentActivityCardProps {
  activity: RecentActivityItem[];
}

function formatRelativeTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    if (isNaN(date.getTime())) return dateString;
    const now = new Date();
    const diffSec = Math.floor((now.getTime() - date.getTime()) / 1000);
    if (diffSec < 60) return "just now";
    const diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) return `${diffMin}m ago`;
    const diffHours = Math.floor(diffMin / 60);
    if (diffHours < 24) return `${diffHours}h ago`;
    const diffDays = Math.floor(diffHours / 24);
    if (diffDays < 30) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  } catch {
    return dateString;
  }
}

function formatActionBadge(action: string) {
  const act = action.toLowerCase();
  if (act === "create") return "bg-emerald-100 text-emerald-800";
  if (act === "update") return "bg-sky-100 text-sky-800";
  if (act === "delete") return "bg-rose-100 text-rose-800";
  return "bg-slate-100 text-slate-800";
}

export function RecentActivityCard({ activity }: RecentActivityCardProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col h-full">
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2">
          <Activity className="h-5 w-5 text-emerald-600" />
          <h3 className="text-base font-semibold text-slate-900">Recent Activity</h3>
        </div>
        <span className="text-xs text-slate-400">Last 20 events</span>
      </div>

      <div className="mt-4 flex-1">
        {activity.length === 0 ? (
          <div className="flex h-36 flex-col items-center justify-center text-center">
            <Activity className="h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm font-medium text-slate-600">No activity recorded yet</p>
            <p className="text-xs text-slate-400">Audit logs will appear here as you create or edit items</p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {activity.map((item, idx) => (
              <li key={idx} className="py-2.5 px-1">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm text-slate-800">
                      <span className="font-medium text-slate-900">
                        {item.actor_name || "System"}
                      </span>{" "}
                      <span
                        className={`inline-block rounded-xs px-1.5 py-0.2 text-[10px] font-semibold uppercase ${formatActionBadge(
                          item.action,
                        )}`}
                      >
                        {item.action}
                      </span>{" "}
                      <span className="font-mono text-xs text-slate-600">
                        {item.object_type.split(".").pop()}
                      </span>
                    </p>
                    {item.object_repr && (
                      <p className="truncate text-xs text-slate-500 mt-0.5" title={item.object_repr}>
                        "{item.object_repr}"
                      </p>
                    )}
                  </div>
                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-400 whitespace-nowrap shrink-0 mt-0.5">
                    <Clock className="h-3 w-3" />
                    {formatRelativeTime(item.ts)}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
