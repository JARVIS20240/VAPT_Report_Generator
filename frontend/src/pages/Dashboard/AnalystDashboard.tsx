import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { DashboardMeData } from "@/lib/types";
import { SeverityDistributionChart } from "./components/SeverityDistributionChart";
import { MyOpenReportsCard } from "./components/MyOpenReportsCard";
import { MyProjectsCard } from "./components/MyProjectsCard";
import { RecentActivityCard } from "./components/RecentActivityCard";
import {
  SeverityDistributionSkeleton,
  CardListSkeleton,
  RecentActivitySkeleton,
} from "./components/DashboardSkeletons";

async function fetchDashboardMe(): Promise<DashboardMeData> {
  const { data } = await api.get<DashboardMeData>("/dashboard/me");
  return data;
}

export default function AnalystDashboard() {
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
    queryKey: ["dashboard", "me"],
    queryFn: fetchDashboardMe,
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
          <h2 className="mt-2 text-base font-semibold text-rose-900">Failed to load dashboard</h2>
          <p className="mt-1 text-sm text-rose-700">
            {(error as Error)?.message || "An unexpected error occurred while fetching your dashboard."}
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
    my_projects = [],
    my_open_reports = [],
    severity_distribution,
    recent_activity = [],
  } = data || {};

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6">
      {/* Header — Always Visible */}
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Welcome, {user?.first_name ? `${user.first_name} ${user.last_name || ""}`.trim() : user?.email}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Analyst Overview • Active engagements & assigned reports
          </p>
        </div>
        <button
          type="button"
          onClick={handleRefresh}
          disabled={isFetching || isManualRefreshing}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors disabled:opacity-60 cursor-pointer shadow-2xs"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 text-slate-500 ${
              isFetching || isManualRefreshing ? "animate-spin" : ""
            }`}
          />
          Refresh
        </button>
      </header>

      {/* Content Area: Skeleton loading effect when fetching, or live cards */}
      {showSkeleton ? (
        <div className="space-y-6">
          <SeverityDistributionSkeleton />
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <CardListSkeleton />
            <CardListSkeleton />
          </div>
          <RecentActivitySkeleton />
        </div>
      ) : (
        <>
          {/* Severity Distribution Chart */}
          <section>
            <SeverityDistributionChart
              distribution={severity_distribution}
              title="My Findings Severity Distribution"
            />
          </section>

          {/* Grid: Open Reports + Projects */}
          <section className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <MyOpenReportsCard reports={my_open_reports} />
            <MyProjectsCard projects={my_projects} />
          </section>

          {/* Recent Activity */}
          <section>
            <RecentActivityCard activity={recent_activity} />
          </section>
        </>
      )}
    </main>
  );
}
