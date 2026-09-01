import { useState } from "react";
import { X, Check, Copy, Cpu, AlertTriangle, ShieldCheck } from "lucide-react";
import type { AICallRecord } from "@/lib/types";

interface AICallDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  call: AICallRecord | null;
}

export function AICallDetailModal({ isOpen, onClose, call }: AICallDetailModalProps) {
  const [copiedField, setCopiedField] = useState<string | null>(null);

  if (!isOpen || !call) return null;

  const copyToClipboard = (text: string, field: string) => {
    navigator.clipboard.writeText(text);
    setCopiedField(field);
    setTimeout(() => setCopiedField(null), 2000);
  };

  const formattedDate = new Date(call.ts).toLocaleString();

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="ai-call-detail-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
    >
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-xl bg-white shadow-2xl overflow-hidden border border-slate-200">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 bg-slate-50">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-100 text-indigo-700">
              <Cpu className="h-5 w-5" />
            </div>
            <div>
              <h3 id="ai-call-detail-title" className="text-base font-semibold text-slate-900">
                AI Call Details #{call.id}
              </h3>
              <p className="text-xs text-slate-500">{formattedDate}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 transition-colors"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Status & Error Banner */}
          {!call.succeeded && call.error_message && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-start gap-2.5">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-rose-600" />
              <div>
                <span className="font-semibold block mb-0.5">Execution Failed:</span>
                <span>{call.error_message}</span>
              </div>
            </div>
          )}

          {/* Key Metadata Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 rounded-lg bg-slate-50 p-4 border border-slate-200 text-xs">
            <div>
              <span className="text-slate-500 block mb-0.5">Feature</span>
              <span className="font-semibold text-slate-900 capitalize">
                {call.feature.replace("_", " ")}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block mb-0.5">Status</span>
              <span
                className={`inline-flex items-center px-2 py-0.5 rounded-full font-medium ${
                  call.succeeded
                    ? "bg-emerald-100 text-emerald-800"
                    : "bg-rose-100 text-rose-800"
                }`}
              >
                {call.succeeded ? "Succeeded" : "Failed"}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block mb-0.5">Latency</span>
              <span className="font-mono text-slate-800">
                {call.latency_ms !== null ? `${call.latency_ms} ms` : "—"}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block mb-0.5">Tokens (In / Out)</span>
              <span className="font-mono text-slate-800">
                {call.tokens_in ?? "—"} / {call.tokens_out ?? "—"}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block mb-0.5">Provider</span>
              <span className="font-medium text-slate-800">{call.provider}</span>
            </div>
            <div>
              <span className="text-slate-500 block mb-0.5">Model</span>
              <span className="font-mono text-[11px] text-slate-800 truncate block" title={call.model}>
                {call.model}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block mb-0.5">Prompt Version</span>
              <span className="font-mono text-slate-800">{call.prompt_version}</span>
            </div>
            <div>
              <span className="text-slate-500 block mb-0.5">Actor</span>
              <span className="text-slate-800 truncate block" title={call.actor_email}>
                {call.actor_email}
              </span>
            </div>
            {call.finding && (
              <div>
                <span className="text-slate-500 block mb-0.5">Finding</span>
                <span className="font-mono text-slate-800">
                  #{call.finding_serial ?? call.finding} (ID: {call.finding})
                </span>
              </div>
            )}
            {call.report && (
              <div>
                <span className="text-slate-500 block mb-0.5">Report</span>
                <span className="font-mono text-slate-800">
                  {call.report_code ?? `#${call.report}`}
                </span>
              </div>
            )}
          </div>

          {/* Privacy Note */}
          <div className="flex items-center gap-1.5 text-xs text-slate-500 bg-indigo-50/50 p-2.5 rounded-lg border border-indigo-100">
            <ShieldCheck className="h-4 w-4 text-indigo-600 shrink-0" />
            <span>
              <strong>Privacy Guaranteed:</strong> Client-sensitive network addresses, domains, and emails were redacted prior to provider submission.
            </span>
          </div>

          {/* Input Hash */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <span className="text-xs font-semibold text-slate-700">SHA-256 Input Hash</span>
              <button
                type="button"
                onClick={() => copyToClipboard(call.input_hash, "hash")}
                className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1"
              >
                {copiedField === "hash" ? (
                  <>
                    <Check className="h-3 w-3 text-emerald-600" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" /> Copy
                  </>
                )}
              </button>
            </div>
            <div className="rounded-md bg-slate-100 p-2 font-mono text-xs text-slate-700 select-all break-all border border-slate-200">
              {call.input_hash}
            </div>
          </div>

          {/* Redacted Prompt */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <span className="text-xs font-semibold text-slate-700">Redacted Input Prompt</span>
              <button
                type="button"
                onClick={() => copyToClipboard(call.input_redacted, "input")}
                className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1"
              >
                {copiedField === "input" ? (
                  <>
                    <Check className="h-3 w-3 text-emerald-600" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" /> Copy
                  </>
                )}
              </button>
            </div>
            <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-md bg-slate-900 p-3 font-mono text-xs text-slate-100 leading-relaxed border border-slate-800">
              {call.input_redacted}
            </pre>
          </div>

          {/* Output */}
          {call.output && (
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-semibold text-slate-700">Generated Output</span>
                <button
                  type="button"
                  onClick={() => copyToClipboard(call.output, "output")}
                  className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1"
                >
                  {copiedField === "output" ? (
                    <>
                      <Check className="h-3 w-3 text-emerald-600" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3" /> Copy
                    </>
                  )}
                </button>
              </div>
              <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-md bg-slate-50 p-3 font-sans text-xs text-slate-800 leading-relaxed border border-slate-200">
                {call.output}
              </pre>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="border-t border-slate-200 px-6 py-3 bg-slate-50 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
