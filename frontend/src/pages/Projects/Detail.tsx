import { useState, useEffect, useMemo, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useBlocker, Link, useParams, useNavigate } from "react-router-dom";
import { AxiosError } from "axios";
import { FileText, Pencil, Trash2, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DeleteModal } from "@/components/DeleteModal";
import { useNotification } from "@/lib/notifications";
import type { ProjectRecord, ReportRecord, ReportType } from "@/lib/types";

async function fetchProject(id: string): Promise<ProjectRecord> {
  const { data } = await api.get<ProjectRecord>(`/projects/${id}`);
  return data;
}

async function listReports(projectId: string): Promise<ReportRecord[]> {
  const { data } = await api.get<ReportRecord[]>("/reports", {
    params: { project: projectId },
  });
  return data;
}

async function createReport(payload: {
  project_id: number;
  title: string;
  report_code: string;
  type: ReportType;
}): Promise<ReportRecord> {
  const { data } = await api.post<ReportRecord>("/reports", payload);
  return data;
}

async function patchReport(
  id: number,
  payload: Partial<{
    title: string;
    report_code: string;
    type: ReportType;
  }>
): Promise<ReportRecord> {
  const { data } = await api.patch<ReportRecord>(`/reports/${id}`, payload);
  return data;
}

const TYPE_LABEL: Record<ReportType, string> = {
  certin_olpst: "CERT-IN OLPST",
  generic: "Generic",
};

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const projectId = id!;
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { notify } = useNotification();

  const [editingReport, setEditingReport] = useState<ReportRecord | null>(null);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [reportToDelete, setReportToDelete] = useState<ReportRecord | null>(null);
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  // Form fields state
  const [title, setTitle] = useState("");
  const [code, setCode] = useState("");
  const [type, setType] = useState<ReportType>("certin_olpst");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const {
    data: project,
    isPending: isProjectPending,
    isError: isProjectError,
    error: projectError,
  } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => fetchProject(projectId),
  });

  const {
    data: reports = [],
    isLoading: isReportsLoading,
    isFetching,
    refetch,
  } = useQuery({
    queryKey: ["reports", { project: projectId }],
    queryFn: () => listReports(projectId),
  });

  const handleRefresh = async () => {
    setIsManualRefreshing(true);
    try {
      await Promise.all([
        refetch(),
        new Promise((resolve) => setTimeout(resolve, 600)),
      ]);
    } finally {
      setIsManualRefreshing(false);
    }
  };

  const createMut = useMutation({
    mutationFn: createReport,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["reports", { project: projectId }] });
      notify({ type: "success", message: "Report created successfully." });
      resetForm();
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, ...patch }: { id: number; title: string; report_code: string; type: ReportType }) =>
      patchReport(id, patch),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["reports", { project: projectId }] });
      notify({ type: "success", message: `Report ${updated.title} updated successfully.` });
      resetForm();
    },
  });

  const deleteProjectMut = useMutation({
    mutationFn: async () => {
      await api.delete(`/projects/${projectId}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["clients"] });
      navigate("/clients");
    },
  });

  const deleteReportMut = useMutation({
    mutationFn: async (reportId: number) => {
      await api.delete(`/reports/${reportId}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["reports", { project: projectId }] });
      if (editingReport && reportToDelete && editingReport.id === reportToDelete.id) {
        resetForm();
      }
    },
  });

  function resetForm() {
    setEditingReport(null);
    setTitle("");
    setCode("");
    setType("certin_olpst");
  }

  function handleSelectReportForEdit(r: ReportRecord) {
    if (isDirty) {
      const confirmSwitch = window.confirm(
        "You have unsaved changes in the report form. Discard and edit this report?"
      );
      if (!confirmSwitch) return;
    }
    setEditingReport(r);
    setTitle(r.title);
    setCode(r.report_code);
    setType(r.type);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // Calculate dirty state
  const isDirty = useMemo(() => {
    if (editingReport) {
      return (
        title !== editingReport.title ||
        code !== editingReport.report_code ||
        type !== editingReport.type
      );
    }
    return Boolean(title.trim() || code.trim() || type !== "certin_olpst");
  }, [editingReport, title, code, type]);

  // Browser refresh/close alert
  useEffect(() => {
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      if (isDirty && !isSubmitting) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [isDirty, isSubmitting]);

  // Route change blocker
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && !isSubmitting && currentLocation.pathname !== nextLocation.pathname
  );

  async function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      if (editingReport) {
        await updateMut.mutateAsync({
          id: editingReport.id,
          title,
          report_code: code,
          type,
        });
      } else {
        await createMut.mutateAsync({
          project_id: Number(projectId),
          title,
          report_code: code,
          type,
        });
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  const canManageProject = user?.role === "admin" || user?.role === "lead";
  const activeMutation = editingReport ? updateMut : createMut;
  const errMsg = (activeMutation.error as AxiosError<Record<string, string[] | string>>)?.response?.data;

  if (isProjectPending) {
    return <main className="mx-auto max-w-5xl p-6 text-slate-500">Loading project…</main>;
  }

  if (isProjectError || !project) {
    const errDetail =
      (projectError as AxiosError<{ detail?: string }>)?.response?.data?.detail ??
      "Failed to load project.";
    return (
      <main className="mx-auto max-w-5xl p-6">
        <div className="rounded-md bg-rose-50 p-4 text-rose-700">
          <h2 className="font-semibold">Error</h2>
          <p>{errDetail}</p>
          <Link to="/clients" className="mt-2 inline-block text-sm hover:underline">
            ← Back to Clients
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <nav className="text-sm text-slate-500">
        <Link to="/clients" className="hover:text-slate-900">Clients</Link>
        <span className="mx-2">/</span>
        <Link to={`/clients/${project.client}`} className="hover:text-slate-900">
          {project.client_name}
        </Link>
        <span className="mx-2">/</span>
        <span className="text-slate-900">{project.name}</span>
      </nav>

      <header className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            {project.name}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Lead: {project.lead?.email ?? "—"} • {project.members.length} member{project.members.length === 1 ? "" : "s"}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={handleRefresh}
            disabled={isFetching || isManualRefreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shadow-2xs disabled:opacity-60 cursor-pointer"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 text-slate-500 ${
                isFetching || isManualRefreshing ? "animate-spin" : ""
              }`}
            />
            Refresh
          </button>
          {canManageProject && (
            <button
              type="button"
              title="Delete project"
              onClick={() => setShowDeleteModal(true)}
              className="inline-flex items-center gap-1 text-xs font-medium text-slate-400 hover:text-rose-600 p-1.5 rounded-lg border border-transparent hover:border-slate-200 transition-colors"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          )}
        </div>
      </header>

      {/* Top Card: Create / Edit Report */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs transition-all">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            {editingReport ? (
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                <Pencil className="h-5 w-5" />
              </div>
            ) : (
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                <FileText className="h-5 w-5" />
              </div>
            )}
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {editingReport ? `Edit Report: ${editingReport.title}` : "Create Report"}
              </h2>
              {editingReport && (
                <p className="text-xs text-slate-500">
                  Update report title, reference code, or template standard.
                </p>
              )}
            </div>
          </div>
          {editingReport && (
            <button
              type="button"
              onClick={() => {
                if (isDirty) {
                  const confirmCancel = window.confirm(
                    "You have unsaved changes. Discard and cancel editing?"
                  );
                  if (!confirmCancel) return;
                }
                resetForm();
              }}
              className="text-xs font-medium text-slate-500 hover:text-slate-800 transition-colors"
            >
              Cancel Edit
            </button>
          )}
        </div>

        <form onSubmit={handleFormSubmit} className="mt-5 grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="sm:col-span-3">
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Report Title <span className="text-rose-500">*</span>
            </label>
            <input
              required
              placeholder="Report title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
            />
          </div>

          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Report Code <span className="text-rose-500">*</span>
            </label>
            <input
              required
              placeholder="Report code (e.g. ACME-WEB-2026-01)"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Standard / Type</label>
            <select
              value={type}
              onChange={(e) => setType(e.target.value as ReportType)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
            >
              <option value="certin_olpst">CERT-IN OLPST</option>
              <option value="generic">Generic</option>
            </select>
          </div>

          {errMsg && (
            <div className="sm:col-span-3 rounded-md bg-rose-50 p-3 text-xs text-rose-700 border border-rose-200">
              {typeof errMsg === "string"
                ? errMsg
                : Object.entries(errMsg)
                    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
                    .join(" • ")}
            </div>
          )}

          <div className="sm:col-span-3 flex items-center justify-end gap-3 pt-2">
            {editingReport && (
              <button
                type="button"
                onClick={() => {
                  if (isDirty) {
                    const confirmCancel = window.confirm(
                      "You have unsaved changes. Discard and cancel editing?"
                    );
                    if (!confirmCancel) return;
                  }
                  resetForm();
                }}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 transition-colors"
              >
                Cancel
              </button>
            )}
            <button
              type="submit"
              disabled={activeMutation.isPending}
              className="rounded-md bg-slate-900 px-5 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50 transition-colors shadow-2xs"
            >
              {activeMutation.isPending
                ? "Saving…"
                : editingReport
                ? "Save Changes"
                : "Create Report"}
            </button>
          </div>
        </form>
      </section>

      {/* Reports Table */}
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 bg-slate-50/50 px-6 py-4 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Reports under {project.name}</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Click on a report to view findings or use Edit to adjust details.
            </p>
          </div>
          <span className="text-xs font-medium text-slate-500 bg-slate-200/60 px-2.5 py-1 rounded-full">
            {reports.length} {reports.length === 1 ? "report" : "reports"}
          </span>
        </div>

        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500 bg-slate-50/30">
            <tr>
              <th className="px-6 py-3 font-medium">Title</th>
              <th className="px-6 py-3 font-medium">Code</th>
              <th className="px-6 py-3 font-medium">Type</th>
              <th className="px-6 py-3 font-medium">Status</th>
              <th className="px-6 py-3 font-medium">Submitter</th>
              <th className="px-6 py-3 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isReportsLoading || isManualRefreshing ? (
              Array.from({ length: 3 }).map((_, idx) => (
                <tr key={idx} className="animate-pulse">
                  <td className="px-6 py-4"><div className="h-4 w-36 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-28 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-24 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-6 w-20 rounded-full bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-32 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4 text-right"><div className="ml-auto h-4 w-16 rounded-sm bg-slate-200" /></td>
                </tr>
              ))
            ) : reports.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-6 py-8 text-center text-slate-500">
                  No reports yet.
                </td>
              </tr>
            ) : (
              reports.map((r) => {
                const isCurrentlyEditing = editingReport?.id === r.id;

                return (
                  <tr
                    key={r.id}
                    className={`transition-colors ${
                      isCurrentlyEditing
                        ? "bg-indigo-50/60 font-medium"
                        : "hover:bg-slate-50/60"
                    }`}
                  >
                    <td className="px-6 py-3.5 font-medium text-slate-900">
                      <Link to={`/reports/${r.id}`} className="hover:text-indigo-600 hover:underline transition-colors">
                        {r.title}
                      </Link>
                    </td>
                    <td className="px-6 py-3.5 text-slate-700 font-mono text-xs">{r.report_code}</td>
                    <td className="px-6 py-3.5 text-slate-700">{TYPE_LABEL[r.type]}</td>
                    <td className="px-6 py-3.5">
                      <StatusPill status={r.status} locked={r.is_locked} />
                    </td>
                    <td className="px-6 py-3.5 text-slate-700">{r.submitter_email}</td>
                    <td className="px-6 py-3.5 text-right">
                      <div className="flex items-center justify-end gap-3">
                        <button
                          type="button"
                          onClick={() => handleSelectReportForEdit(r)}
                          className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-indigo-600 transition-colors"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit
                        </button>
                        {canManageProject && (
                          <button
                            type="button"
                            title="Delete report"
                            onClick={() => setReportToDelete(r)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-rose-600 hover:text-rose-800 transition-colors"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </section>

      {/* Delete Project Modal */}
      <DeleteModal
        isOpen={showDeleteModal}
        onClose={() => setShowDeleteModal(false)}
        onConfirm={async () => {
          await deleteProjectMut.mutateAsync();
        }}
        title="Delete project"
        message="Delete this project and all related reports? This action cannot be undone."
        requireTyping="DELETE"
        successMessage="Project deleted successfully."
      />

      {/* Delete Report Modal */}
      <DeleteModal
        isOpen={reportToDelete !== null}
        onClose={() => setReportToDelete(null)}
        onConfirm={async () => {
          if (reportToDelete) await deleteReportMut.mutateAsync(reportToDelete.id);
        }}
        title="Delete report"
        message={`Delete report "${reportToDelete?.title}" and all its findings? This action cannot be undone.`}
        requireTyping="DELETE"
        successMessage="Report deleted successfully."
      />

      {/* Unsaved Changes Blocker Modal */}
      {blocker.state === "blocked" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Unsaved Changes</h3>
            <p className="mt-2 text-sm text-slate-600">
              You have unsaved changes in the report form. Leave without saving?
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
    </main>
  );
}

function StatusPill({ status, locked }: { status: string; locked: boolean }) {
  const cls =
    status === "final"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : status === "preview"
      ? "bg-amber-50 text-amber-700 border-amber-200"
      : "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold border ${cls}`}>
      {status}
      {locked && " · locked"}
    </span>
  );
}
