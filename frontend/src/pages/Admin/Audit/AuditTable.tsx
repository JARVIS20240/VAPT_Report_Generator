import { ChevronLeft, ChevronRight, Eye, Clock, Layers } from "lucide-react";
import type { AuditLogEntry } from "@/lib/types";

interface AuditTableProps {
  logs: AuditLogEntry[];
  count: number;
  page: number;
  pageSize: number;
  isLoading: boolean;
  onPageChange: (newPage: number) => void;
  onPageSizeChange: (newPageSize: number) => void;
  onSelectLog: (log: AuditLogEntry) => void;
}

export function AuditTable({
  logs,
  count,
  page,
  pageSize,
  isLoading,
  onPageChange,
  onPageSizeChange,
  onSelectLog,
}: AuditTableProps) {
  const totalPages = Math.ceil(count / pageSize) || 1;
  const startEntry = count === 0 ? 0 : (page - 1) * pageSize + 1;
  const endEntry = Math.min(page * pageSize, count);

  const getActionBadge = (action: string) => {
    switch (action.toLowerCase()) {
      case "create":
        return <span className="inline-flex rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold uppercase text-emerald-800">Create</span>;
      case "update":
        return <span className="inline-flex rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-bold uppercase text-sky-800">Update</span>;
      case "delete":
        return <span className="inline-flex rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold uppercase text-rose-800">Delete</span>;
      default:
        return <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-800">{action}</span>;
    }
  };

  const getCleanModelName = (objectType: string) => {
    const parts = objectType.split(".");
    return parts[parts.length - 1] || objectType;
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-hidden flex flex-col">
      {/* Table Area */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead className="border-b border-slate-200 bg-slate-50/80 text-slate-600 font-semibold uppercase">
            <tr>
              <th className="py-3 px-4 w-40">Timestamp</th>
              <th className="py-3 px-4 w-44">Actor</th>
              <th className="py-3 px-4 w-24 text-center">Action</th>
              <th className="py-3 px-4 w-40">Object Type</th>
              <th className="py-3 px-4">Target Object</th>
              <th className="py-3 px-4 w-28 text-right">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading ? (
              Array.from({ length: pageSize }).map((_, idx) => (
                <tr key={idx} className="animate-pulse">
                  <td className="py-3.5 px-4"><div className="h-4 w-28 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-32 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4 text-center"><div className="h-4 w-14 bg-slate-200 rounded-sm mx-auto" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-24 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-48 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4 text-right"><div className="h-4 w-16 bg-slate-200 rounded-sm ml-auto" /></td>
                </tr>
              ))
            ) : logs.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-12 text-center text-slate-500">
                  <Layers className="mx-auto h-8 w-8 text-slate-300 mb-2" />
                  <p className="text-sm font-medium text-slate-700">No audit logs found</p>
                  <p className="text-xs text-slate-400 mt-0.5">Try clearing or adjusting your filters</p>
                </td>
              </tr>
            ) : (
              logs.map((log) => (
                <tr
                  key={log.id}
                  onClick={() => onSelectLog(log)}
                  className="hover:bg-slate-50/80 cursor-pointer transition-colors group"
                >
                  <td className="py-3 px-4 text-slate-500 font-mono whitespace-nowrap">
                    <div className="flex items-center gap-1.5">
                      <Clock className="h-3 w-3 text-slate-400 shrink-0" />
                      <span>{new Date(log.ts).toLocaleString()}</span>
                    </div>
                  </td>
                  <td className="py-3 px-4 font-medium text-slate-900">
                    <span className="truncate block" title={log.actor_name || "System"}>
                      {log.actor_name || "System"}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-center">{getActionBadge(log.action)}</td>
                  <td className="py-3 px-4">
                    <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                      {getCleanModelName(log.object_type)}
                    </span>
                  </td>
                  <td className="py-3 px-4">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-slate-400">#{log.object_id}</span>
                      {log.object_repr && (
                        <span className="truncate max-w-xs text-slate-800 font-medium" title={log.object_repr}>
                          {log.object_repr}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-3 px-4 text-right" onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      onClick={() => onSelectLog(log)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-100 hover:text-slate-900 transition-colors shadow-2xs group-hover:border-slate-300"
                    >
                      <Eye className="h-3 w-3 text-slate-400" />
                      Diff
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      <div className="flex flex-col sm:flex-row items-center justify-between border-t border-slate-200 bg-slate-50/60 px-5 py-3 gap-3">
        <div className="flex items-center gap-4 text-xs text-slate-600">
          <span>
            Showing <strong className="text-slate-900">{startEntry}</strong> to{" "}
            <strong className="text-slate-900">{endEntry}</strong> of{" "}
            <strong className="text-slate-900">{count}</strong> entries
          </span>
          <div className="flex items-center gap-1.5">
            <span>Per page:</span>
            <select
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800 focus:outline-hidden"
            >
              <option value={10}>10</option>
              <option value={25}>25</option>
              <option value={50}>50</option>
              <option value={100}>100</option>
            </select>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={page <= 1 || isLoading}
            onClick={() => onPageChange(page - 1)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40 disabled:pointer-events-none transition-colors shadow-2xs"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Previous
          </button>
          <span className="text-xs text-slate-600 font-medium px-1">
            Page {page} of {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages || isLoading}
            onClick={() => onPageChange(page + 1)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40 disabled:pointer-events-none transition-colors shadow-2xs"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
