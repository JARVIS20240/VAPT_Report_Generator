import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { useOutletContext, useParams } from "react-router-dom";
import { CheckCircle2, Download, FileText, Loader2, RefreshCw, XCircle } from "lucide-react";

import { api } from "@/lib/api";
import type { ReportRecord } from "@/lib/types";
import { ReportTabPlaceholder } from "./Detail";

async function fetchReportPreview(reportId: string | number): Promise<{ html: string; warnings?: string[] }> {
  const { data } = await api.post<{ html: string; warnings?: string[] }>(
    `/reports/${reportId}/preview/`,
  );
  return data;
}

export const ContextTab = () => (
  <ReportTabPlaceholder title="Shared report context" phase="Phase 6" />
);

export const PreviewTab = () => {
  const params = useParams<{ id: string }>();
  const outletCtx = useOutletContext<{ report?: ReportRecord } | null>();
  const reportId = params.id || outletCtx?.report?.id;

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["reportPreview", reportId],
    queryFn: () => fetchReportPreview(reportId!),
    enabled: Boolean(reportId),
    staleTime: 0,
    refetchOnMount: "always",
  });

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">
        Loading report preview...
      </div>
    );
  }

  if (isError || !data?.html) {
    const errData = (error as AxiosError<{ error?: string; details?: string[] }>)?.response?.data;
    const errMsg = errData?.error || "Unable to load preview.";
    const details = errData?.details || [];

    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-slate-900">
        <h3 className="font-semibold text-rose-800">{errMsg}</h3>
        {details.length > 0 && (
          <ul className="mt-2 list-inside list-disc text-sm text-rose-700 space-y-1">
            {details.map((d, idx) => (
              <li key={idx}>{d}</li>
            ))}
          </ul>
        )}
        <button
          type="button"
          onClick={() => refetch()}
          className="mt-4 rounded-md bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
        >
          Retry Preview
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {data.warnings && data.warnings.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-800">
          <strong>Warnings:</strong>
          <ul className="mt-1 list-inside list-disc space-y-0.5">
            {data.warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}
      <iframe
        srcDoc={data.html}
        title="Report Preview"
        className="w-full min-h-[900px] h-[calc(100vh-220px)] rounded-xl border border-slate-200 bg-white shadow-sm"
      />
    </div>
  );
};

interface ExportTaskResponse {
  task_id: string;
  status_url: string;
}

interface TaskStatusResponse {
  status: "PENDING" | "STARTED" | "PROGRESS" | "SUCCESS" | "FAILURE" | string;
  result?: {
    status?: string;
    file_path?: string;
    error?: string;
  } | null;
  error?: string;
}

export const ExportTab = () => {
  const params = useParams<{ id: string }>();
  const outletCtx = useOutletContext<{ report?: ReportRecord } | null>();
  const reportId = params.id || outletCtx?.report?.id;

  const [taskId, setTaskId] = useState<string | null>(null);
  const [statusUrl, setStatusUrl] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  // Poll task status every 2 seconds when taskId and statusUrl are present until SUCCESS or FAILURE
  const { data: taskData, isError: isTaskQueryError } = useQuery<TaskStatusResponse>({
    queryKey: ["exportTaskStatus", taskId],
    queryFn: async () => {
      const { data } = await api.get<TaskStatusResponse>(statusUrl!);
      return data;
    },
    enabled: Boolean(taskId && statusUrl),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "SUCCESS" || status === "FAILURE") {
        return false;
      }
      return 2000;
    },
  });

  const handleGeneratePdf = async () => {
    if (!reportId) return;
    setIsGenerating(true);
    setExportError(null);
    setTaskId(null);
    setStatusUrl(null);

    try {
      const { data } = await api.post<ExportTaskResponse>(`/reports/${reportId}/export?format=pdf`);
      setTaskId(data.task_id);
      // status_url from backend is e.g. "/api/tasks/{id}/" — strip the leading "/api"
      // because the axios `api` instance already has baseURL="/api"
      const relativeStatusUrl = data.status_url.replace(/^\/api/, "");
      setStatusUrl(relativeStatusUrl);
    } catch (err) {
      const axiosErr = err as AxiosError<{ error?: string }>;
      setExportError(axiosErr.response?.data?.error || "Failed to trigger PDF export.");
    } finally {
      setIsGenerating(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!taskId) return;
    setIsDownloading(true);
    try {
      const response = await api.get(`/reports/download-pdf/?task_id=${taskId}`, {
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(new Blob([response.data], { type: "application/pdf" }));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", `report_${reportId}.pdf`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      const axiosErr = err as AxiosError<{ error?: string }>;
      setExportError(axiosErr.response?.data?.error || "Failed to download PDF file.");
    } finally {
      setIsDownloading(false);
    }
  };

  const [isExportingDocx, setIsExportingDocx] = useState(false);

  const handleExportDocx = async () => {
    if (!reportId) return;
    setIsExportingDocx(true);
    setExportError(null);

    try {
      const response = await api.post(`/reports/${reportId}/export?format=docx`, null, {
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(
        new Blob([response.data], {
          type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        })
      );
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", `report_${reportId}.docx`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      const axiosErr = err as AxiosError<{ error?: string }>;
      setExportError(axiosErr.response?.data?.error || "Failed to export DOCX file.");
    } finally {
      setIsExportingDocx(false);
    }
  };

  const currentStatus = taskData?.status;
  const isTaskSuccess = currentStatus === "SUCCESS";
  const isTaskFailure = currentStatus === "FAILURE" || isTaskQueryError;
  const isTaskRunning = Boolean(taskId) && !isTaskSuccess && !isTaskFailure;

  const failureMessage =
    exportError ||
    (isTaskQueryError ? "Failed to poll task status." : taskData?.result?.error || taskData?.error || "Task failed to generate PDF.");

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm space-y-6">
        <div>
          <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            <FileText className="h-6 w-6 text-indigo-600" />
            Export Report
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Generate and download your penetration testing report in PDF or Microsoft Word (DOCX) format.
          </p>
        </div>

        <div className="border-t border-slate-100 pt-6 space-y-4">
          {/* Word (DOCX) Document Card */}
          <div className="flex items-center justify-between rounded-xl bg-slate-50 p-6 border border-slate-100">
            <div>
              <h3 className="font-semibold text-slate-900">Microsoft Word (DOCX)</h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Editable Word document with visual parity, severity chart & findings.
              </p>
            </div>
            <button
              type="button"
              onClick={handleExportDocx}
              disabled={isExportingDocx}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {isExportingDocx ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Download className="h-4 w-4" />
              )}
              {isExportingDocx ? "Exporting..." : "Export DOCX"}
            </button>
          </div>

          {/* Initial State for PDF (Not started) */}
          {!taskId && !isGenerating && !exportError && (
            <div className="flex items-center justify-between rounded-xl bg-slate-50 p-6 border border-slate-100">
              <div>
                <h3 className="font-semibold text-slate-900">PDF Document</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  WeasyPrint CSS Paged Media layout with cover, header/footer & charts.
                </p>
              </div>
              <button
                type="button"
                onClick={handleGeneratePdf}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-indigo-700 transition-colors"
              >
                <FileText className="h-4 w-4" />
                Generate PDF
              </button>
            </div>
          )}

          {/* Triggering / Generating State */}
          {(isGenerating || isTaskRunning) && (
            <div className="rounded-xl border border-indigo-100 bg-indigo-50/50 p-6 text-indigo-900 flex flex-col items-center justify-center space-y-3 text-center">
              <Loader2 className="h-8 w-8 animate-spin text-indigo-600" />
              <div>
                <h3 className="font-semibold text-indigo-900">⏳ Generating PDF...</h3>
                <p className="text-xs text-indigo-700 mt-1">
                  WeasyPrint is rendering the report into PDF format. Please wait a moment.
                </p>
              </div>
            </div>
          )}

          {/* Task Success State */}
          {isTaskSuccess && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-6 text-slate-900 flex flex-col sm:flex-row items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-8 w-8 text-emerald-600 shrink-0" />
                <div>
                  <h3 className="font-semibold text-emerald-950">✓ PDF Ready</h3>
                  <p className="text-xs text-emerald-700 mt-0.5">
                    Your report PDF has been successfully generated and is ready for download.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 w-full sm:w-auto">
                <button
                  type="button"
                  onClick={handleDownloadPdf}
                  disabled={isDownloading}
                  className="inline-flex flex-1 sm:flex-none items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-emerald-700 disabled:opacity-50 transition-colors"
                >
                  {isDownloading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Download className="h-4 w-4" />
                  )}
                  Download PDF
                </button>
                <button
                  type="button"
                  onClick={handleGeneratePdf}
                  title="Re-generate PDF"
                  className="rounded-lg border border-emerald-300 bg-white p-2.5 text-emerald-700 hover:bg-emerald-100/50 transition-colors"
                >
                  <RefreshCw className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* Task Failure State */}
          {(isTaskFailure || (exportError && !isGenerating)) && (
            <div className="rounded-xl border border-rose-200 bg-rose-50/50 p-6 text-slate-900 space-y-4">
              <div className="flex items-start gap-3">
                <XCircle className="h-6 w-6 text-rose-600 shrink-0 mt-0.5" />
                <div>
                  <h3 className="font-semibold text-rose-900">❌ Export Notice</h3>
                  <p className="text-xs text-rose-700 mt-1">{failureMessage}</p>
                </div>
              </div>
              <div className="pt-2 flex justify-end">
                <button
                  type="button"
                  onClick={handleGeneratePdf}
                  className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2 text-xs font-medium text-white shadow-sm hover:bg-rose-700 transition-colors"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
