import { useState, useEffect, useMemo } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useOutletContext, useBlocker } from "react-router-dom";
import { Save } from "lucide-react";

import { api } from "@/lib/api";
import { useNotification } from "@/lib/notifications";
import type { ReportRecord, SharedReportContextRecord } from "@/lib/types";

import { ManpowerTable } from "./ManpowerTable";
import { StandardsTable } from "./StandardsTable";
import { ToolsTable } from "./ToolsTable";
import { KeyObservations } from "./KeyObservations";
import { AIAssist } from "@/components/AIAssist";

export default function ContextTab() {
  const { report } = useOutletContext<{ report: ReportRecord }>();
  const qc = useQueryClient();
  const { notify } = useNotification();

  const [contextData, setContextData] = useState<SharedReportContextRecord | null>(null);
  const [savedData, setSavedData] = useState<SharedReportContextRecord | null>(null);
  const [loading, setLoading] = useState(true);

  // Fetch initial data manually instead of useQuery to manage local state for form easily
  useEffect(() => {
    let mounted = true;
    api.get<SharedReportContextRecord>(`/reports/${report.id}/context/`)
      .then((res) => {
        if (mounted) {
          const data = res.data;
          if (data.draft_key_observations) {
            data.key_observations = data.draft_key_observations;
          }
          setContextData(data);
          setSavedData(JSON.parse(JSON.stringify(data)));
          setLoading(false);
        }
      })
      .catch((err) => {
        console.error("Failed to load context", err);
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [report.id]);

  const patchMut = useMutation({
    mutationFn: async (payload: SharedReportContextRecord) => {
      const { data } = await api.put<SharedReportContextRecord>(
        `/reports/${report.id}/context/finalize/`,
        payload
      );
      return data;
    },
    onSuccess: (data) => {
      setContextData(data);
      setSavedData(JSON.parse(JSON.stringify(data)));
      qc.invalidateQueries({ queryKey: ["report", report.id] });
      notify({ type: "success", message: "Context finalized successfully." });
    },
    onError: () => {
      notify({ type: "error", message: "Failed to finalize context." });
    },
  });

  const isDirty = useMemo(() => {
    if (!contextData || !savedData) return false;
    return JSON.stringify(contextData) !== JSON.stringify(savedData);
  }, [contextData, savedData]);

  useEffect(() => {
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      if (isDirty && !patchMut.isPending) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [isDirty, patchMut.isPending]);

  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && !patchMut.isPending && currentLocation.pathname !== nextLocation.pathname
  );

  if (loading) {
    return <div className="p-4 text-sm text-slate-500">Loading context...</div>;
  }

  if (!contextData) {
    return <div className="p-4 text-sm text-rose-500">Failed to load context.</div>;
  }

  const handleUpdate = (field: keyof SharedReportContextRecord, value: any) => {
    setContextData((prev) => prev ? { ...prev, [field]: value } : prev);
  };

  const handleSave = () => {
    if (contextData) {
      patchMut.mutate(contextData);
    }
  };

  return (
    <>
      <div className="space-y-8">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900">Vulnerable Location</h2>
        <p className="mb-4 text-sm text-slate-500">
          The single source of truth for the application's base URL/IP, referenced by all findings.
        </p>
        <input
          type="text"
          className="w-full rounded-md border-slate-300 shadow-sm focus:border-slate-500 focus:ring-slate-500 sm:text-sm"
          value={contextData.vulnerable_location}
          onChange={(e) => setContextData((p) => p ? { ...p, vulnerable_location: e.target.value } : p)}
          placeholder="e.g. https://example.com or 192.168.1.100"
        />
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Executive Summary (Key Observations)</h2>
            <p className="text-sm text-slate-500">High-level summary of the engagement findings.</p>
          </div>
          <AIAssist
            feature="executive-summary"
            reportId={report.id}
            onKeep={(generatedSummary) => {
              handleUpdate("key_observations", generatedSummary);
            }}
            disabled={report.is_locked}
          />
        </div>
        <KeyObservations
          reportId={report.id}
          value={contextData.key_observations}
          onChange={(val: string) => handleUpdate("key_observations", val)}
        />
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-4 text-lg font-semibold text-slate-900">Manpower</h2>
        <ManpowerTable
          data={contextData.manpower}
          onChange={(val: SharedReportContextRecord["manpower"]) => handleUpdate("manpower", val)}
        />
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-4 text-lg font-semibold text-slate-900">Standards</h2>
        <StandardsTable
          data={contextData.standards}
          onChange={(val: SharedReportContextRecord["standards"]) => handleUpdate("standards", val)}
        />
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-4 text-lg font-semibold text-slate-900">Tools Used</h2>
        <ToolsTable
          data={contextData.tools}
          onChange={(val: SharedReportContextRecord["tools"]) => handleUpdate("tools", val)}
        />
      </section>

      <div className="flex justify-end pt-4 border-t border-slate-200">
        <button
          type="button"
          onClick={handleSave}
          disabled={patchMut.isPending}
          className="flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <Save className="h-4 w-4" />
          {patchMut.isPending ? "Finalizing..." : "Finalize Context"}
        </button>
      </div>
    </div>

      {blocker.state === "blocked" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Unsaved Changes</h3>
            <p className="mt-2 text-sm text-slate-600">
              You have unsaved changes. Leave without saving?
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => blocker.reset()}
                className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Stay on page
              </button>
              <button
                type="button"
                onClick={() => blocker.proceed()}
                className="rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800"
              >
                Leave without saving
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
