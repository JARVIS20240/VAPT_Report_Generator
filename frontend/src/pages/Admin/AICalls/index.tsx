import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Cpu, RefreshCw, AlertCircle } from "lucide-react";

import { api } from "@/lib/api";
import type { AICallRecord, PaginatedAICallResponse } from "@/lib/types";
import { AICallFilters } from "./AICallFilters";
import { AICallTable } from "./AICallTable";
import { AICallDetailModal } from "./AICallDetailModal";

async function fetchAICalls(params: Record<string, string>): Promise<PaginatedAICallResponse> {
  const query = new URLSearchParams(params).toString();
  const { data } = await api.get<PaginatedAICallResponse>(`/admin/ai-calls${query ? `?${query}` : ""}`);
  return data;
}

export default function AdminAICallsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedCall, setSelectedCall] = useState<AICallRecord | null>(null);
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  const feature = searchParams.get("feature") || "";
  const succeeded = searchParams.get("succeeded") || "";
  const provider = searchParams.get("provider") || "";
  const findingId = searchParams.get("finding_id") || "";
  const reportId = searchParams.get("report_id") || "";
  const dateFrom = searchParams.get("date_from") || "";
  const dateTo = searchParams.get("date_to") || "";
  const page = Number(searchParams.get("page")) || 1;
  const pageSize = Number(searchParams.get("page_size")) || 10;

  // Build query parameter map
  const queryParams: Record<string, string> = {
    page: String(page),
    page_size: String(pageSize),
  };
  if (feature) queryParams.feature = feature;
  if (succeeded) queryParams.succeeded = succeeded;
  if (provider) queryParams.provider = provider;
  if (findingId) queryParams.finding_id = findingId;
  if (reportId) queryParams.report_id = reportId;
  if (dateFrom) queryParams.date_from = dateFrom;
  if (dateTo) queryParams.date_to = dateTo;

  const {
    data,
    isLoading,
    isError,
    error,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: ["admin-ai-calls", queryParams],
    queryFn: () => fetchAICalls(queryParams),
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

  const handleFilterChange = (updates: {
    feature?: string;
    succeeded?: string;
    provider?: string;
    findingId?: string;
    reportId?: string;
    dateFrom?: string;
    dateTo?: string;
  }) => {
    const next = new URLSearchParams(searchParams);
    if (updates.feature !== undefined) {
      if (updates.feature) next.set("feature", updates.feature);
      else next.delete("feature");
    }
    if (updates.succeeded !== undefined) {
      if (updates.succeeded) next.set("succeeded", updates.succeeded);
      else next.delete("succeeded");
    }
    if (updates.provider !== undefined) {
      if (updates.provider) next.set("provider", updates.provider);
      else next.delete("provider");
    }
    if (updates.findingId !== undefined) {
      if (updates.findingId) next.set("finding_id", updates.findingId);
      else next.delete("finding_id");
    }
    if (updates.reportId !== undefined) {
      if (updates.reportId) next.set("report_id", updates.reportId);
      else next.delete("report_id");
    }
    if (updates.dateFrom !== undefined) {
      if (updates.dateFrom) next.set("date_from", updates.dateFrom);
      else next.delete("date_from");
    }
    if (updates.dateTo !== undefined) {
      if (updates.dateTo) next.set("date_to", updates.dateTo);
      else next.delete("date_to");
    }
    // Reset to page 1 on filter change
    next.set("page", "1");
    setSearchParams(next);
  };

  const handleClearFilters = () => {
    const next = new URLSearchParams();
    next.set("page", "1");
    next.set("page_size", String(pageSize));
    setSearchParams(next);
  };

  const handlePageChange = (newPage: number) => {
    const next = new URLSearchParams(searchParams);
    next.set("page", String(newPage));
    setSearchParams(next);
  };

  const handlePageSizeChange = (newPageSize: number) => {
    const next = new URLSearchParams(searchParams);
    next.set("page_size", String(newPageSize));
    next.set("page", "1");
    setSearchParams(next);
  };

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6">
      {/* Header */}
      <header className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2">
            <Cpu className="h-6 w-6 text-slate-700" />
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">AI Call Audit History</h1>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Immutable audit trail of all AI Assist requests, token usage, latency, and sanitized prompt executions
          </p>
        </div>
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
      </header>

      {/* Error Banner */}
      {isError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
            <span>{(error as Error)?.message || "Failed to load AI call history."}</span>
          </div>
          <button
            type="button"
            onClick={handleRefresh}
            className="font-semibold text-rose-900 hover:underline"
          >
            Retry
          </button>
        </div>
      )}

      {/* Filter Controls */}
      <AICallFilters
        feature={feature}
        succeeded={succeeded}
        provider={provider}
        findingId={findingId}
        reportId={reportId}
        dateFrom={dateFrom}
        dateTo={dateTo}
        onFilterChange={handleFilterChange}
        onClear={handleClearFilters}
      />

      {/* AI Call Table with Skeleton Loader */}
      <AICallTable
        calls={data?.results || []}
        count={data?.count || 0}
        page={page}
        pageSize={pageSize}
        isLoading={isLoading || isManualRefreshing}
        onPageChange={handlePageChange}
        onPageSizeChange={handlePageSizeChange}
        onSelectCall={(call) => setSelectedCall(call)}
      />

      {/* Detail Modal */}
      <AICallDetailModal
        isOpen={Boolean(selectedCall)}
        onClose={() => setSelectedCall(null)}
        call={selectedCall}
      />
    </main>
  );
}
