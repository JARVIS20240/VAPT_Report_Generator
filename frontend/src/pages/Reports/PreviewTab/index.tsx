import { useState, useEffect, useRef, useCallback } from "react";
import { useOutletContext } from "react-router-dom";
import { RefreshCw, AlertTriangle } from "lucide-react";

import { api } from "@/lib/api";
import type { ReportRecord } from "@/lib/types";

type PreviewState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "success"; html: string }
  | { phase: "error"; message: string };

export default function PreviewTab() {
  const { report } = useOutletContext<{ report: ReportRecord }>();
  const reportId = report.id;

  const [state, setState] = useState<PreviewState>({ phase: "idle" });
  const abortRef = useRef<AbortController | null>(null);

  const fetchPreview = useCallback(async () => {
    // Cancel any in-flight request
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setState({ phase: "loading" });

    try {
      const { data } = await api.post<{ html: string }>(
        `/reports/${reportId}/preview/`,
        null,
        { signal: controller.signal }
      );
      if (!controller.signal.aborted) {
        setState({ phase: "success", html: data.html });
      }
    } catch (err: unknown) {
      if (controller.signal.aborted) return;

      let message = "Failed to generate preview. Please try again.";
      if (
        err &&
        typeof err === "object" &&
        "response" in err &&
        (err as { response?: { status?: number } }).response?.status
      ) {
        const status = (err as { response: { status: number } }).response.status;
        if (status === 400) message = "Report data is incomplete. Please check the context and findings.";
        else if (status === 403) message = "You don't have permission to preview this report.";
        else if (status >= 500) message = "Server error while generating preview. Please try again later.";
      }
      setState({ phase: "error", message });
    }
  }, [reportId]);

  // Auto-fetch on mount
  useEffect(() => {
    fetchPreview();
    return () => {
      abortRef.current?.abort();
    };
  }, [fetchPreview]);

  return (
    <div className="flex flex-col gap-4 h-[calc(100vh-280px)]">
      {/* Toolbar */}
      <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm shrink-0">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">HTML Preview</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Live snapshot of the current report data.
          </p>
        </div>
        <button
          type="button"
          onClick={fetchPreview}
          disabled={state.phase === "loading"}
          className="flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${state.phase === "loading" ? "animate-spin" : ""}`}
          />
          {state.phase === "loading" ? "Generating…" : "Refresh Preview"}
        </button>
      </div>

      {/* Content Area */}
      <div className="flex-1 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {state.phase === "idle" && (
          <div
            role="status"
            aria-live="polite"
            className="flex h-full items-center justify-center text-sm text-slate-400"
          >
            Preview will appear here.
          </div>
        )}

        {state.phase === "loading" && (
          <div
            role="status"
            aria-live="polite"
            aria-label="Generating report preview"
            className="flex h-full flex-col items-center justify-center gap-3"
          >
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-slate-700" />
            <p className="text-sm text-slate-500">Building preview from report data…</p>
          </div>
        )}

        {state.phase === "error" && (
          <div
            role="status"
            aria-live="polite"
            className="flex h-full flex-col items-center justify-center gap-4 p-6"
          >
            <div className="flex flex-col items-center gap-2 text-center">
              <AlertTriangle className="h-8 w-8 text-amber-500" />
              <p className="text-sm font-medium text-slate-800">Preview Failed</p>
              <p className="text-sm text-slate-500 max-w-sm">{state.message}</p>
            </div>
            <button
              type="button"
              onClick={fetchPreview}
              className="flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 transition-colors"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        )}

        {state.phase === "success" && (
          <iframe
            srcDoc={state.html}
            sandbox="allow-same-origin"
            title="Report Preview"
            style={{ width: "100%", height: "100%", border: "none" }}
          />
        )}
      </div>
    </div>
  );
}
