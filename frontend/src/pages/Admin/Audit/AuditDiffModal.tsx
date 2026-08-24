import { useState, useEffect } from "react";
import { X, Code, Columns, Clock, User as UserIcon } from "lucide-react";
import type { AuditLogEntry } from "@/lib/types";

interface AuditDiffModalProps {
  log: AuditLogEntry | null;
  onClose: () => void;
}

export function AuditDiffModal({ log, onClose }: AuditDiffModalProps) {
  const [viewMode, setViewMode] = useState<"visual" | "json">("visual");

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  if (!log) return null;

  const before = log.before || {};
  const after = log.after || {};

  const allKeys = Array.from(new Set([...Object.keys(before), ...Object.keys(after)])).sort();

  const getActionBadgeClass = (action: string) => {
    switch (action.toLowerCase()) {
      case "create":
        return "bg-emerald-100 text-emerald-800 border-emerald-200";
      case "update":
        return "bg-sky-100 text-sky-800 border-sky-200";
      case "delete":
        return "bg-rose-100 text-rose-800 border-rose-200";
      default:
        return "bg-slate-100 text-slate-800 border-slate-200";
    }
  };

  const formatValue = (val: any) => {
    if (val === null || val === undefined) return <span className="text-slate-400 italic">null</span>;
    if (typeof val === "boolean") return <span className="font-mono text-indigo-600">{val ? "true" : "false"}</span>;
    if (typeof val === "object") return <pre className="font-mono text-xs whitespace-pre-wrap">{JSON.stringify(val, null, 2)}</pre>;
    if (typeof val === "string" && val.length === 0) return <span className="text-slate-400 italic">empty string</span>;
    return <span className="font-mono text-xs">{String(val)}</span>;
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4 overflow-y-auto">
      <div
        className="relative w-full max-w-4xl rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden flex flex-col max-h-[90vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/80 px-6 py-4">
          <div className="flex items-center gap-3">
            <span
              className={`rounded-md border px-2.5 py-0.5 text-xs font-bold uppercase tracking-wider ${getActionBadgeClass(
                log.action,
              )}`}
            >
              {log.action}
            </span>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                {log.object_type.split(".").pop()} #{log.object_id}
              </h2>
              {log.object_repr && (
                <p className="text-xs text-slate-500 truncate max-w-md" title={log.object_repr}>
                  {log.object_repr}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* View Mode Toggle */}
            <div className="flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setViewMode("visual")}
                className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === "visual"
                    ? "bg-slate-900 text-white shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <Columns className="h-3.5 w-3.5" />
                Diff View
              </button>
              <button
                type="button"
                onClick={() => setViewMode("json")}
                className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === "json"
                    ? "bg-slate-900 text-white shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <Code className="h-3.5 w-3.5" />
                Raw JSON
              </button>
            </div>

            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 transition-colors"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Metadata Strip */}
        <div className="flex flex-wrap items-center gap-6 border-b border-slate-100 bg-slate-50/40 px-6 py-2.5 text-xs text-slate-600">
          <div className="flex items-center gap-1.5">
            <UserIcon className="h-3.5 w-3.5 text-slate-400" />
            <span className="font-semibold text-slate-700">Actor:</span>
            <span>{log.actor_name || "System"}</span>
            {log.actor_id && <span className="text-slate-400 font-mono">(ID: {log.actor_id})</span>}
          </div>
          <div className="flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-slate-400" />
            <span className="font-semibold text-slate-700">Timestamp:</span>
            <span className="font-mono">{new Date(log.ts).toLocaleString()}</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="font-semibold text-slate-700">Target Model:</span>
            <span className="font-mono text-slate-600">{log.object_type}</span>
          </div>
        </div>

        {/* Body Content */}
        <div className="flex-1 overflow-y-auto p-6">
          {viewMode === "visual" ? (
            <div>
              {allKeys.length === 0 ? (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-8 text-center text-sm text-slate-500">
                  No field-level diff data recorded for this event.
                </div>
              ) : (
                <div className="rounded-xl border border-slate-200 overflow-hidden">
                  <table className="w-full text-left text-sm border-collapse">
                    <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                      <tr>
                        <th className="py-2.5 px-4 w-1/4">Field</th>
                        <th className="py-2.5 px-4 w-[37.5%]">Before</th>
                        <th className="py-2.5 px-4 w-[37.5%]">After</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {allKeys.map((key) => {
                        const valBefore = before[key];
                        const valAfter = after[key];
                        const isChanged = JSON.stringify(valBefore) !== JSON.stringify(valAfter);

                        return (
                          <tr
                            key={key}
                            className={
                              isChanged
                                ? "bg-amber-50/40 hover:bg-amber-50/70 transition-colors"
                                : "hover:bg-slate-50/50 transition-colors"
                            }
                          >
                            <td className="py-3 px-4 font-mono text-xs font-semibold text-slate-800 align-top">
                              <div className="flex items-center gap-1.5">
                                <span>{key}</span>
                                {isChanged && (
                                  <span className="h-1.5 w-1.5 rounded-full bg-amber-500" title="Changed field" />
                                )}
                              </div>
                            </td>
                            <td
                              className={`py-3 px-4 align-top ${
                                isChanged && valBefore !== undefined
                                  ? "bg-rose-50/60 text-rose-900"
                                  : "text-slate-700"
                              }`}
                            >
                              {valBefore !== undefined ? (
                                formatValue(valBefore)
                              ) : (
                                <span className="text-xs text-slate-400 italic">Not set</span>
                              )}
                            </td>
                            <td
                              className={`py-3 px-4 align-top ${
                                isChanged && valAfter !== undefined
                                  ? "bg-emerald-50/60 text-emerald-900 font-medium"
                                  : "text-slate-700"
                              }`}
                            >
                              {valAfter !== undefined ? (
                                formatValue(valAfter)
                              ) : (
                                <span className="text-xs text-slate-400 italic">Deleted / None</span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ) : (
            /* Raw JSON View */
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="rounded-xl border border-slate-200 bg-slate-900 p-4 text-slate-100 overflow-x-auto">
                <p className="text-xs font-semibold uppercase tracking-wider text-rose-400 mb-2">
                  Before Payload
                </p>
                <pre className="font-mono text-xs text-slate-300">
                  {JSON.stringify(before, null, 2)}
                </pre>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-900 p-4 text-slate-100 overflow-x-auto">
                <p className="text-xs font-semibold uppercase tracking-wider text-emerald-400 mb-2">
                  After Payload
                </p>
                <pre className="font-mono text-xs text-slate-300">
                  {JSON.stringify(after, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="border-t border-slate-200 bg-slate-50 px-6 py-3 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg bg-slate-800 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-900 transition-colors shadow-2xs"
          >
            Close Diff
          </button>
        </div>
      </div>
    </div>
  );
}
