import { useState, useRef, useCallback, useEffect } from "react";
import { useOutletContext } from "react-router-dom";
import { FileDown, FileText, RefreshCw, CheckCircle2, AlertTriangle, Clock } from "lucide-react";

import { api } from "@/lib/api";
import type { ReportRecord } from "@/lib/types";

// ─── Types ───────────────────────────────────────────────────────────────────

type DocxState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "success" }
  | { phase: "error"; message: string };

type PdfTaskStatus = "PENDING" | "STARTED" | "SUCCESS" | "FAILURE";

type PdfState =
  | { phase: "idle" }
  | { phase: "submitting" }
  | { phase: "polling"; taskId: string; status: PdfTaskStatus }
  | { phase: "success"; downloadUrl: string; filename: string }
  | { phase: "error"; message: string };

interface TaskStatusResponse {
  status: PdfTaskStatus;
  result: { download_url: string; filename: string } | null;
}

// ─── DOCX Panel ──────────────────────────────────────────────────────────────

function DocxPanel({ reportId }: { reportId: number }) {
  const [state, setState] = useState<DocxState>({ phase: "idle" });
  const abortRef = useRef<AbortController | null>(null);

  const exportDocx = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setState({ phase: "loading" });

    try {
      const response = await api.post(
        `/reports/${reportId}/export/?format=docx`,
        null,
        { responseType: "blob", signal: controller.signal }
      );

      if (controller.signal.aborted) return;

      const contentDisposition = response.headers["content-disposition"] as string | undefined;
      const filenameMatch = contentDisposition?.match(/filename="?([^";\n]+)"?/);
      const filename = filenameMatch?.[1] ?? "Report.docx";

      const url = URL.createObjectURL(new Blob([response.data as BlobPart]));
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);

      setState({ phase: "success" });
    } catch (err: unknown) {
      if (controller.signal.aborted) return;

      let message = "Failed to generate the Word document. Please try again.";
      if (
        err &&
        typeof err === "object" &&
        "response" in err
      ) {
        const status = (err as { response: { status: number } }).response?.status;
        if (status === 400) message = "No template is assigned to this report. Please assign a template first.";
        else if (status === 403) message = "You don't have permission to export this report.";
        else if (status >= 500) message = "Server error during DOCX generation. Please try again later.";
      }
      setState({ phase: "error", message });
    }
  }, [reportId]);

  useEffect(() => () => { abortRef.current?.abort(); }, []);

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex items-start gap-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-slate-100">
          <FileText className="h-5 w-5 text-slate-600" />
        </div>
        <div className="flex-1">
          <h3 className="font-semibold text-slate-900">Export as Word (.docx)</h3>
          <p className="mt-1 text-sm text-slate-500">
            Download a fully rendered Word document using the assigned template.
            Generated synchronously — your download will begin immediately.
          </p>

          {state.phase === "error" && (
            <div
              role="status"
              aria-live="polite"
              className="mt-3 flex items-start gap-2 rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              {state.message}
            </div>
          )}

          {state.phase === "success" && (
            <div
              role="status"
              aria-live="polite"
              className="mt-3 flex items-center gap-2 rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-700"
            >
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              Document downloaded successfully.
            </div>
          )}

          <button
            type="button"
            onClick={exportDocx}
            disabled={state.phase === "loading"}
            className="mt-4 flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
          >
            {state.phase === "loading" ? (
              <>
                <RefreshCw className="h-4 w-4 animate-spin" />
                Generating…
              </>
            ) : (
              <>
                <FileDown className="h-4 w-4" />
                Download DOCX
              </>
            )}
          </button>
        </div>
      </div>
    </section>
  );
}

// ─── PDF Panel ────────────────────────────────────────────────────────────────

const POLL_INTERVAL_MS = 3000;

function PdfPanel({ reportId }: { reportId: number }) {
  const [state, setState] = useState<PdfState>({ phase: "idle" });
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const pollTask = useCallback(async (taskId: string) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const { data } = await api.get<TaskStatusResponse>(`/tasks/${taskId}/`, {
        signal: controller.signal,
      });

      if (controller.signal.aborted) return;

      setState((prev) =>
        prev.phase === "polling" ? { ...prev, status: data.status } : prev
      );

      if (data.status === "SUCCESS" && data.result) {
        stopPolling();
        setState({
          phase: "success",
          downloadUrl: data.result.download_url,
          filename: data.result.filename,
        });
      } else if (data.status === "FAILURE") {
        stopPolling();
        setState({ phase: "error", message: "PDF generation failed on the server. Please try again." });
      }
    } catch (err: unknown) {
      if ((err as { name?: string })?.name === "CanceledError") return;
      // Non-fatal: keep polling unless it's a hard 403/401
      if (
        err &&
        typeof err === "object" &&
        "response" in err
      ) {
        const status = (err as { response: { status: number } }).response?.status;
        if (status === 403 || status === 401) {
          stopPolling();
          setState({ phase: "error", message: "You are not authorized to view this task." });
        }
      }
    }
  }, [stopPolling]);

  const startExportPdf = useCallback(async () => {
    stopPolling();
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setState({ phase: "submitting" });

    try {
      const { data } = await api.post<{ task_id: string; status_url: string }>(
        `/reports/${reportId}/export/?format=pdf`,
        null,
        { signal: controller.signal }
      );

      if (controller.signal.aborted) return;

      const taskId = data.task_id;
      setState({ phase: "polling", taskId, status: "PENDING" });

      // Start polling
      pollRef.current = setInterval(() => pollTask(taskId), POLL_INTERVAL_MS);
      // Fire immediately on first tick
      pollTask(taskId);
    } catch (err: unknown) {
      if (controller.signal.aborted) return;

      let message = "Failed to start PDF generation. Please try again.";
      if (
        err &&
        typeof err === "object" &&
        "response" in err
      ) {
        const status = (err as { response: { status: number } }).response?.status;
        if (status === 400) message = "No template is assigned to this report. Please assign a template first.";
        else if (status === 403) message = "You don't have permission to export this report.";
        else if (status === 501) message = "PDF export is not configured on this server.";
        else if (status >= 500) message = "Server error while starting PDF task. Please try again later.";
      }
      setState({ phase: "error", message });
    }
  }, [reportId, pollTask, stopPolling]);

  // Cleanup on unmount
  useEffect(() => () => {
    stopPolling();
    abortRef.current?.abort();
  }, [stopPolling]);

  const downloadPdf = useCallback((downloadUrl: string, filename: string) => {
    const link = document.createElement("a");
    link.href = downloadUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
  }, []);

  const statusLabel: Record<PdfTaskStatus, string> = {
    PENDING: "Queued — waiting for a worker…",
    STARTED: "Rendering document and converting to PDF…",
    SUCCESS: "Done",
    FAILURE: "Failed",
  };

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex items-start gap-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-red-50">
          <FileDown className="h-5 w-5 text-red-600" />
        </div>
        <div className="flex-1">
          <h3 className="font-semibold text-slate-900">Export as PDF</h3>
          <p className="mt-1 text-sm text-slate-500">
            Generates a PDF via LibreOffice conversion. This runs in the background —
            the page will poll for progress and offer a download link when ready.
          </p>

          {/* Polling progress */}
          {state.phase === "polling" && (
            <div
              role="status"
              aria-live="polite"
              aria-label="PDF generation in progress"
              className="mt-4 flex flex-col gap-2"
            >
              <div className="flex items-center gap-2 text-sm text-slate-700">
                <div className="h-4 w-4 animate-spin rounded-full border-2 border-slate-200 border-t-slate-700 shrink-0" />
                <span>{statusLabel[state.status]}</span>
              </div>
              <div className="text-xs text-slate-400 flex items-center gap-1">
                <Clock className="h-3 w-3" />
                Task ID: <code className="ml-1 font-mono">{state.taskId.slice(0, 16)}…</code>
              </div>
              {/* Progress bar */}
              <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                <div
                  className="h-full w-1/2 rounded-full bg-slate-700 origin-left animate-pulse"
                  aria-hidden="true"
                />
              </div>
            </div>
          )}

          {/* Success */}
          {state.phase === "success" && (
            <div
              role="status"
              aria-live="polite"
              className="mt-4 flex items-center justify-between rounded-md bg-emerald-50 px-3 py-2"
            >
              <div className="flex items-center gap-2 text-sm text-emerald-700">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                PDF is ready — <span className="font-medium">{state.filename}</span>
              </div>
              <button
                type="button"
                onClick={() => downloadPdf(state.downloadUrl, state.filename)}
                className="flex items-center gap-1.5 rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800 transition-colors"
              >
                <FileDown className="h-3.5 w-3.5" />
                Download
              </button>
            </div>
          )}

          {/* Error */}
          {state.phase === "error" && (
            <div
              role="status"
              aria-live="polite"
              className="mt-4 flex items-start gap-2 rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              {state.message}
            </div>
          )}

          <div className="mt-4 flex gap-2">
            <button
              type="button"
              onClick={startExportPdf}
              disabled={state.phase === "submitting" || state.phase === "polling"}
              className="flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
            >
              {state.phase === "submitting" || state.phase === "polling" ? (
                <>
                  <RefreshCw className="h-4 w-4 animate-spin" />
                  {state.phase === "submitting" ? "Starting…" : "Processing…"}
                </>
              ) : (
                <>
                  <FileDown className="h-4 w-4" />
                  {state.phase === "success" ? "Re-generate PDF" : "Generate PDF"}
                </>
              )}
            </button>

            {state.phase === "error" && (
              <button
                type="button"
                onClick={startExportPdf}
                className="flex items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 transition-colors"
              >
                <RefreshCw className="h-4 w-4" />
                Retry
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

// ─── Root Export Tab ──────────────────────────────────────────────────────────

export default function ExportTab() {
  const { report } = useOutletContext<{ report: ReportRecord }>();

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
        <p className="text-xs text-slate-500">
          Exports use the template assigned to this report, or the system default template if none is assigned.
          Make sure the report context and findings are finalized before exporting.
        </p>
      </div>

      <DocxPanel reportId={report.id} />
      <PdfPanel reportId={report.id} />
    </div>
  );
}
