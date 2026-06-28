import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { Link, NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { Trash2 } from "lucide-react";

import { DeleteModal } from "@/components/DeleteModal";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import type { ReportRecord, ReportStatus } from "@/lib/types";

async function fetchReport(id: string): Promise<ReportRecord> {
  const { data } = await api.get<ReportRecord>(`/reports/${id}`);
  return data;
}

async function patchReport(
  id: string,
  payload: Partial<Pick<ReportRecord, "status" | "title">>,
): Promise<ReportRecord> {
  const { data } = await api.patch<ReportRecord>(`/reports/${id}`, payload);
  return data;
}

const TABS: { to: string; label: string; phase: string }[] = [
  { to: "context", label: "Context", phase: "Phase 6" },
  { to: "findings", label: "Findings", phase: "Phase 3" },
  { to: "preview", label: "Preview", phase: "Phase 7" },
  { to: "export", label: "Export", phase: "Phase 7" },
];

export default function ReportDetailPage() {
  const { id } = useParams<{ id: string }>();
  const reportId = id!;
  const { user } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [showDeleteModal, setShowDeleteModal] = useState(false);

  const { data: report, isLoading } = useQuery({
    queryKey: ["report", reportId],
    queryFn: () => fetchReport(reportId),
  });

  const statusMut = useMutation({
    mutationFn: (status: ReportStatus) => patchReport(reportId, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["report", reportId] }),
  });

  const deleteMut = useMutation({
    mutationFn: async () => {
      await api.delete(`/reports/${reportId}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["reports"] });
      navigate(`/projects/${report?.project}`);
    },
  });

  if (isLoading || !report) {
    return <main className="mx-auto max-w-5xl p-6 text-sm text-slate-500">Loading…</main>;
  }

  const adminLead = user?.role === "admin" || user?.role === "lead";
  const errMsg = (statusMut.error as AxiosError<{ detail?: string }>)?.response?.data?.detail;

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6">
      <nav className="text-sm text-slate-500">
        <Link to="/clients" className="hover:text-slate-900">Clients</Link>
        <span className="mx-2">/</span>
        <Link to={`/clients/${report.client_id}`} className="hover:text-slate-900">
          {report.client_name}
        </Link>
        <span className="mx-2">/</span>
        <Link to={`/projects/${report.project}`} className="hover:text-slate-900">
          {report.project_name}
        </Link>
        <span className="mx-2">/</span>
        <span className="text-slate-900">{report.report_code}</span>
      </nav>

      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">{report.title}</h1>
          <p className="text-sm text-slate-500">
            {report.report_code} • {report.type === "certin_olpst" ? "CERT-IN OLPST" : "Generic"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={report.status} locked={report.is_locked} />
          <StatusActions
            current={report.status}
            locked={report.is_locked}
            adminLead={adminLead}
            onChange={(s) => statusMut.mutate(s)}
            pending={statusMut.isPending}
          />
          {adminLead && (
            <button
              type="button"
              title="Delete report"
              onClick={() => setShowDeleteModal(true)}
              className="text-slate-400 hover:text-rose-600 disabled:opacity-50 ml-2"
              disabled={report.is_locked && user?.role !== "admin"}
            >
              <Trash2 className="h-5 w-5" />
            </button>
          )}
        </div>
      </header>

      {errMsg && (
        <p className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700">{errMsg}</p>
      )}

      <nav className="flex gap-1 border-b border-slate-200">
        {TABS.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            className={({ isActive }) =>
              cn(
                "px-4 py-2 text-sm",
                isActive
                  ? "border-b-2 border-slate-900 font-medium text-slate-900"
                  : "text-slate-500 hover:text-slate-900",
              )
            }
          >
            {t.label}
          </NavLink>
        ))}
      </nav>

      <Outlet context={{ report }} />

      <DeleteModal
        isOpen={showDeleteModal}
        onClose={() => setShowDeleteModal(false)}
        onConfirm={async () => {
          await deleteMut.mutateAsync();
        }}
        title="Delete report"
        message="Delete this report and its findings/screenshots? This action cannot be undone."
        requireTyping="DELETE"
        successMessage="Report deleted successfully."
      />
    </main>
  );
}

function StatusBadge({ status, locked }: { status: ReportStatus; locked: boolean }) {
  const cls =
    status === "final"
      ? "bg-emerald-50 text-emerald-700"
      : status === "preview"
      ? "bg-amber-50 text-amber-700"
      : "bg-slate-100 text-slate-600";
  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-medium ${cls}`}>
      {status}{locked && " · locked"}
    </span>
  );
}

function StatusActions({
  current,
  locked,
  adminLead,
  onChange,
  pending,
}: {
  current: ReportStatus;
  locked: boolean;
  adminLead: boolean;
  onChange: (s: ReportStatus) => void;
  pending: boolean;
}) {
  const next: { label: string; status: ReportStatus; disabled: boolean }[] = [
    { label: "Mark draft", status: "draft", disabled: current === "draft" || (locked && !adminLead) },
    { label: "Mark preview", status: "preview", disabled: current === "preview" || (locked && !adminLead) },
    { label: "Mark final", status: "final", disabled: current === "final" || locked || !adminLead },
  ];
  return (
    <div className="flex gap-1">
      {next.map((b) => (
        <button
          key={b.status}
          type="button"
          disabled={b.disabled || pending}
          onClick={() => onChange(b.status)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {b.label}
        </button>
      ))}
    </div>
  );
}

export function ReportTabPlaceholder({
  title,
  phase,
}: {
  title: string;
  phase: string;
}) {
  return (
    <section className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
      <h2 className="text-base font-semibold text-slate-900">{title}</h2>
      <p className="mt-1 text-sm text-slate-500">Lands in {phase}.</p>
    </section>
  );
}
