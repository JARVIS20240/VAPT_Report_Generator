import { ChevronLeft, ChevronRight, Eye, Clock, Layers } from "lucide-react";
import type { AICallRecord } from "@/lib/types";

interface AICallTableProps {
  calls: AICallRecord[];
  count: number;
  page: number;
  pageSize: number;
  isLoading: boolean;
  onPageChange: (newPage: number) => void;
  onPageSizeChange: (newPageSize: number) => void;
  onSelectCall: (call: AICallRecord) => void;
}

export function AICallTable({
  calls,
  count,
  page,
  pageSize,
  isLoading,
  onPageChange,
  onPageSizeChange,
  onSelectCall,
}: AICallTableProps) {
  const totalPages = Math.ceil(count / pageSize) || 1;
  const startEntry = count === 0 ? 0 : (page - 1) * pageSize + 1;
  const endEntry = Math.min(page * pageSize, count);

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-hidden flex flex-col">
      {/* Table Area */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead className="border-b border-slate-200 bg-slate-50/80 text-slate-600 font-semibold uppercase">
            <tr>
              <th className="py-3 px-4 w-40">Time</th>
              <th className="py-3 px-4 w-44">User</th>
              <th className="py-3 px-4 w-36">Feature</th>
              <th className="py-3 px-4 w-28">Provider</th>
              <th className="py-3 px-4 w-44">Model</th>
              <th className="py-3 px-4 w-32">Target</th>
              <th className="py-3 px-4 w-24 text-center">Status</th>
              <th className="py-3 px-4 w-24 text-right">Latency</th>
              <th className="py-3 px-4 w-24 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading ? (
              Array.from({ length: pageSize }).map((_, idx) => (
                <tr key={idx} className="animate-pulse">
                  <td className="py-3.5 px-4"><div className="h-4 w-28 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-32 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-24 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-20 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-36 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4"><div className="h-4 w-20 bg-slate-200 rounded-sm" /></td>
                  <td className="py-3.5 px-4 text-center"><div className="h-4 w-16 bg-slate-200 rounded-sm mx-auto" /></td>
                  <td className="py-3.5 px-4 text-right"><div className="h-4 w-14 bg-slate-200 rounded-sm ml-auto" /></td>
                  <td className="py-3.5 px-4 text-right"><div className="h-4 w-14 bg-slate-200 rounded-sm ml-auto" /></td>
                </tr>
              ))
            ) : calls.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-12 text-center text-slate-500">
                  <Layers className="mx-auto h-8 w-8 text-slate-300 mb-2" />
                  <p className="text-sm font-medium text-slate-700">No AI calls found</p>
                  <p className="text-xs text-slate-400 mt-0.5">Try clearing or adjusting your filters</p>
                </td>
              </tr>
            ) : (
              calls.map((call) => (
                <tr
                  key={call.id}
                  onClick={() => onSelectCall(call)}
                  className="hover:bg-slate-50/80 cursor-pointer transition-colors group"
                >
                  <td className="py-3 px-4 text-slate-500 font-mono whitespace-nowrap">
                    <div className="flex items-center gap-1.5">
                      <Clock className="h-3 w-3 text-slate-400 shrink-0" />
                      <span>{new Date(call.ts).toLocaleString()}</span>
                    </div>
                  </td>
                  <td className="py-3 px-4 font-medium text-slate-900 max-w-[160px]">
                    <div className="truncate font-semibold" title={call.actor_name || call.actor_email}>
                      {call.actor_name || call.actor_email}
                    </div>
                    <div className="text-[11px] text-slate-400 truncate" title={call.actor_email}>
                      {call.actor_email}
                    </div>
                  </td>
                  <td className="py-3 px-4 whitespace-nowrap">
                    <span className="inline-flex items-center rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700 capitalize">
                      {call.feature.replace("_", " ")}
                    </span>
                  </td>
                  <td className="py-3 px-4 whitespace-nowrap capitalize text-slate-700 font-medium">
                    {call.provider}
                  </td>
                  <td className="py-3 px-4 max-w-[160px]">
                    <span className="font-mono text-[11px] text-slate-600 truncate block" title={call.model}>
                      {call.model}
                    </span>
                  </td>
                  <td className="py-3 px-4 whitespace-nowrap font-mono text-[11px]">
                    {call.finding && (
                      <span className="text-slate-800 font-medium">
                        Finding #{call.finding_serial ?? call.finding}
                      </span>
                    )}
                    {call.report && (
                      <span className="text-slate-800 font-medium">
                        Report {call.report_code ?? `#${call.report}`}
                      </span>
                    )}
                    {!call.finding && !call.report && <span className="text-slate-400">—</span>}
                  </td>
                  <td className="py-3 px-4 text-center whitespace-nowrap">
                    <span
                      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
                        call.succeeded
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-rose-100 text-rose-800"
                      }`}
                    >
                      {call.succeeded ? "Succeeded" : "Failed"}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right whitespace-nowrap font-mono text-slate-700">
                    {call.latency_ms !== null ? `${call.latency_ms} ms` : "—"}
                  </td>
                  <td className="py-3 px-4 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      onClick={() => onSelectCall(call)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 hover:text-slate-900 transition-colors shadow-2xs group-hover:border-slate-300"
                    >
                      <Eye className="h-3 w-3 text-slate-400" />
                      Inspect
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
