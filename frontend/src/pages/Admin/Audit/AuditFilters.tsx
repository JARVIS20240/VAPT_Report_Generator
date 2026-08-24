import { useQuery } from "@tanstack/react-query";
import { Filter, RotateCcw, Calendar, User as UserIcon, Tag, Activity } from "lucide-react";
import { api } from "@/lib/api";

interface UserOption {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
}

interface AuditFiltersProps {
  actor: string;
  objectType: string;
  action: string;
  dateFrom: string;
  dateTo: string;
  onChange: (filters: {
    actor?: string;
    objectType?: string;
    action?: string;
    dateFrom?: string;
    dateTo?: string;
  }) => void;
  onClear: () => void;
}

const OBJECT_TYPES = [
  { value: "", label: "All Object Types" },
  { value: "findings.Finding", label: "Finding (findings.Finding)" },
  { value: "reports.Report", label: "Report (reports.Report)" },
  { value: "reports.SharedReportContext", label: "Shared Context (reports.SharedReportContext)" },
  { value: "clients.Project", label: "Project (clients.Project)" },
  { value: "clients.Client", label: "Client (clients.Client)" },
  { value: "accounts.User", label: "User (accounts.User)" },
  { value: "findings.FindingScreenshot", label: "Screenshot (findings.FindingScreenshot)" },
];

const ACTIONS = [
  { value: "", label: "All Actions" },
  { value: "create", label: "Create" },
  { value: "update", label: "Update" },
  { value: "delete", label: "Delete" },
];

async function listUsers(): Promise<UserOption[]> {
  const { data } = await api.get<UserOption[]>("/users");
  return data;
}

export function AuditFilters({
  actor,
  objectType,
  action,
  dateFrom,
  dateTo,
  onChange,
  onClear,
}: AuditFiltersProps) {
  const { data: users = [] } = useQuery({
    queryKey: ["users"],
    queryFn: listUsers,
  });

  const hasActiveFilters = Boolean(actor || objectType || action || dateFrom || dateTo);

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-slate-500" />
          <h3 className="text-sm font-semibold text-slate-900">Filter Audit Trail</h3>
        </div>
        {hasActiveFilters && (
          <button
            type="button"
            onClick={onClear}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-rose-600 hover:text-rose-700 transition-colors"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Clear filters
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {/* Actor */}
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1 flex items-center gap-1">
            <UserIcon className="h-3 w-3 text-slate-400" />
            Actor
          </label>
          <select
            value={actor}
            onChange={(e) => onChange({ actor: e.target.value })}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-slate-900 focus:outline-hidden"
          >
            <option value="">All Actors</option>
            {users.map((u) => (
              <option key={u.id} value={String(u.id)}>
                {u.first_name ? `${u.first_name} ${u.last_name || ""} (${u.email})`.trim() : u.email}
              </option>
            ))}
          </select>
        </div>

        {/* Object Type */}
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1 flex items-center gap-1">
            <Tag className="h-3 w-3 text-slate-400" />
            Object Type
          </label>
          <select
            value={objectType}
            onChange={(e) => onChange({ objectType: e.target.value })}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-slate-900 focus:outline-hidden"
          >
            {OBJECT_TYPES.map((ot) => (
              <option key={ot.value} value={ot.value}>
                {ot.label}
              </option>
            ))}
          </select>
        </div>

        {/* Action */}
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1 flex items-center gap-1">
            <Activity className="h-3 w-3 text-slate-400" />
            Action
          </label>
          <select
            value={action}
            onChange={(e) => onChange({ action: e.target.value })}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-slate-900 focus:outline-hidden"
          >
            {ACTIONS.map((act) => (
              <option key={act.value} value={act.value}>
                {act.label}
              </option>
            ))}
          </select>
        </div>

        {/* Date From */}
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1 flex items-center gap-1">
            <Calendar className="h-3 w-3 text-slate-400" />
            Date From
          </label>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => onChange({ dateFrom: e.target.value })}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-slate-900 focus:outline-hidden"
          />
        </div>

        {/* Date To */}
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1 flex items-center gap-1">
            <Calendar className="h-3 w-3 text-slate-400" />
            Date To
          </label>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => onChange({ dateTo: e.target.value })}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-slate-900 focus:outline-hidden"
          />
        </div>
      </div>
    </div>
  );
}
