import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { Link, useParams } from "react-router-dom";

import { api } from "@/lib/api";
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

const TYPE_LABEL: Record<ReportType, string> = {
  certin_olpst: "CERT-IN OLPST",
  generic: "Generic",
};

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const projectId = id!;
  const qc = useQueryClient();

  const { data: project } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => fetchProject(projectId),
  });
  const { data: reports = [], isLoading } = useQuery({
    queryKey: ["reports", { project: projectId }],
    queryFn: () => listReports(projectId),
  });

  const createMut = useMutation({
    mutationFn: createReport,
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["reports", { project: projectId }] }),
  });

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <nav className="text-sm text-slate-500">
        <Link to="/clients" className="hover:text-slate-900">Clients</Link>
        {project && (
          <>
            <span className="mx-2">/</span>
            <Link
              to={`/clients/${project.client}`}
              className="hover:text-slate-900"
            >
              {project.client_name}
            </Link>
          </>
        )}
        <span className="mx-2">/</span>
        <span className="text-slate-900">{project?.name ?? "…"}</span>
      </nav>

      <header>
        <h1 className="text-2xl font-semibold text-slate-900">
          {project?.name ?? "Loading…"}
        </h1>
        {project && (
          <p className="text-sm text-slate-500">
            Lead: {project.lead?.email ?? "—"} • {project.members.length} member
            {project.members.length === 1 ? "" : "s"}
          </p>
        )}
      </header>

      {project && (
        <CreateReportCard
          projectId={project.id}
          loading={createMut.isPending}
          error={createMut.error}
          onSubmit={(p) => createMut.mutateAsync(p)}
        />
      )}

      <section className="rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Title</th>
              <th className="px-4 py-3 font-medium">Code</th>
              <th className="px-4 py-3 font-medium">Type</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Submitter</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-slate-500">Loading…</td>
              </tr>
            )}
            {!isLoading && reports.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-slate-500">No reports yet.</td>
              </tr>
            )}
            {reports.map((r) => (
              <tr key={r.id} className="border-b border-slate-100 last:border-0">
                <td className="px-4 py-3 font-medium text-slate-900">
                  <Link to={`/reports/${r.id}`} className="hover:underline">
                    {r.title}
                  </Link>
                </td>
                <td className="px-4 py-3 text-slate-700">{r.report_code}</td>
                <td className="px-4 py-3 text-slate-700">{TYPE_LABEL[r.type]}</td>
                <td className="px-4 py-3">
                  <StatusPill status={r.status} locked={r.is_locked} />
                </td>
                <td className="px-4 py-3 text-slate-700">{r.submitter_email}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}

function StatusPill({ status, locked }: { status: string; locked: boolean }) {
  const cls =
    status === "final"
      ? "bg-emerald-50 text-emerald-700"
      : status === "preview"
      ? "bg-amber-50 text-amber-700"
      : "bg-slate-100 text-slate-600";
  return (
    <span className={`inline-flex rounded-full px-2 py-1 text-xs font-medium ${cls}`}>
      {status}
      {locked && " · locked"}
    </span>
  );
}

function CreateReportCard({
  projectId,
  loading,
  error,
  onSubmit,
}: {
  projectId: number;
  loading: boolean;
  error: unknown;
  onSubmit: (payload: {
    project_id: number;
    title: string;
    report_code: string;
    type: ReportType;
  }) => Promise<unknown>;
}) {
  const [title, setTitle] = useState("");
  const [code, setCode] = useState("");
  const [type, setType] = useState<ReportType>("certin_olpst");

  async function handle(e: FormEvent) {
    e.preventDefault();
    await onSubmit({ project_id: projectId, title, report_code: code, type });
    setTitle("");
    setCode("");
    setType("certin_olpst");
  }

  const errMsg = (error as AxiosError<Record<string, string[] | string>>)?.response?.data;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6">
      <h2 className="text-base font-semibold text-slate-900">Create report</h2>
      <form onSubmit={handle} className="mt-4 grid grid-cols-2 gap-3">
        <input
          required
          placeholder="Report title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="col-span-2 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          required
          placeholder="Report code (e.g. ACME-WEB-2026-01)"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={type}
          onChange={(e) => setType(e.target.value as ReportType)}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="certin_olpst">CERT-IN OLPST</option>
          <option value="generic">Generic</option>
        </select>
        {errMsg && (
          <p className="col-span-2 text-sm text-rose-600">
            {typeof errMsg === "string"
              ? errMsg
              : Object.entries(errMsg)
                  .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
                  .join(" • ")}
          </p>
        )}
        <button
          type="submit"
          disabled={loading}
          className="col-span-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {loading ? "Creating…" : "Create report"}
        </button>
      </form>
    </section>
  );
}
