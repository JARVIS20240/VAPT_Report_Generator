import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  RefreshCw,
  Building2,
  FolderKanban,
  FileText,
  ShieldAlert,
  ClipboardList,
} from "lucide-react";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { DashboardTeamData } from "@/lib/types";
import { SeverityDistributionChart } from "./components/SeverityDistributionChart";
import { StatCard } from "./components/StatCard";
import { TeamWorkloadTable } from "./components/TeamWorkloadTable";
import { OverdueReportsCard } from "./components/OverdueReportsCard";
import {
  StatCardSkeleton,
  SeverityDistributionSkeleton,
  TableCardSkeleton,
} from "./components/DashboardSkeletons";

async function fetchDashboardTeam(): Promise<DashboardTeamData> {
  const { data } = await api.get<DashboardTeamData>("/dashboard/team");
  return data;
}

export default function AdminDashboard() {
  const { user } = useAuth();
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  const {
    data,
    isLoading,
    isError,
    error,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: ["dashboard", "admin-team"],
    queryFn: fetchDashboardTeam,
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

  const showSkeleton = isLoading || isManualRefreshing;

  if (isError) {
    return (
      <main className="mx-auto max-w-5xl p-6">
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-center">
          <AlertCircle className="mx-auto h-10 w-10 text-rose-500" />
          <h2 className="mt-2 text-base font-semibold text-rose-900">Failed to load admin dashboard</h2>
          <p className="mt-1 text-sm text-rose-700">
            {(error as Error)?.message || "An unexpected error occurred while fetching system statistics."}
          </p>
          <button
            type="button"
            onClick={handleRefresh}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-700 focus:outline-hidden"
          >
            <RefreshCw className="h-4 w-4" />
            Retry
          </button>
        </div>
      </main>
    );
  }

  const {
    team_workload = [],
    overdue_reports = [],
    tool_wide_stats,
  } = data || {};

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6">
      {/* Header — Always Visible */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Welcome, {user?.first_name ? `${user.first_name} ${user.last_name || ""}`.trim() : user?.email}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Administrator Overview • Organization-wide metrics, team activity & system health
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            to="/admin/audit"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 hover:text-slate-900 transition-colors shadow-2xs"
          >
            <ClipboardList className="h-4 w-4 text-slate-500" />
            View Audit Log
          </Link>
          <button
            type="button"
            onClick={handleRefresh}
            disabled={isFetching || isManualRefreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors shadow-2xs disabled:opacity-60 cursor-pointer"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 text-slate-500 ${
                isFetching || isManualRefreshing ? "animate-spin" : ""
              }`}
            />
            Refresh
          </button>
        </div>
      </header>

      {/* Content Area: Skeleton loading effect when fetching, or live cards */}
      {showSkeleton ? (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <StatCardSkeleton />
            <StatCardSkeleton />
            <StatCardSkeleton />
            <StatCardSkeleton />
          </div>
          <SeverityDistributionSkeleton />
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <TableCardSkeleton />
            <TableCardSkeleton />
          </div>
        </div>
      ) : (
        <>
          {/* Tool-Wide Stat Cards */}
          {tool_wide_stats && (
            <section className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <StatCard
                label="Total Clients"
                value={tool_wide_stats.total_clients}
                icon={<Building2 className="h-6 w-6" />}
                variant="default"
              />
              <StatCard
                label="Active Projects"
                value={tool_wide_stats.total_projects}
                icon={<FolderKanban className="h-6 w-6" />}
                variant="primary"
              />
              <StatCard
                label="Total Reports"
                value={tool_wide_stats.total_reports}
                icon={<FileText className="h-6 w-6" />}
                variant="default"
              />
              <StatCard
                label="Total Findings"
                value={tool_wide_stats.total_findings}
                icon={<ShieldAlert className="h-6 w-6" />}
                variant="warning"
              />
            </section>
          )}

          {/* Tool-Wide Severity Distribution */}
          <section>
            <SeverityDistributionChart
              distribution={tool_wide_stats?.severity_distribution}
              title="Organization-Wide Severity Distribution"
            />
          </section>

          {/* Team Workload & Overdue Reports (Tool-wide) */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <TeamWorkloadTable
              workload={team_workload}
              title="Analyst Workload (All Projects)"
            />
            <OverdueReportsCard
              reports={overdue_reports}
              title="System-Wide Overdue Reports"
            />
          </section>
        </>
      )}
    </main>
  );
}
