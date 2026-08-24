import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck, RefreshCw, AlertCircle } from "lucide-react";

import { api } from "@/lib/api";
import type { AuditLogEntry, PaginatedAuditLogResponse } from "@/lib/types";
import { AuditFilters } from "./AuditFilters";
import { AuditTable } from "./AuditTable";
import { AuditDiffModal } from "./AuditDiffModal";

async function fetchAuditLogs(params: Record<string, string>): Promise<PaginatedAuditLogResponse> {
  const query = new URLSearchParams(params).toString();
  const { data } = await api.get<PaginatedAuditLogResponse>(`/audit${query ? `?${query}` : ""}`);
  return data;
}

export default function AdminAuditPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedLog, setSelectedLog] = useState<AuditLogEntry | null>(null);
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  const actor = searchParams.get("actor") || "";
  const objectType = searchParams.get("object_type") || "";
  const action = searchParams.get("action") || "";
  const dateFrom = searchParams.get("date_from") || "";
  const dateTo = searchParams.get("date_to") || "";
  const page = Number(searchParams.get("page")) || 1;
  const pageSize = Number(searchParams.get("page_size")) || 10;

  // Build query parameter map
  const queryParams: Record<string, string> = {
    page: String(page),
    page_size: String(pageSize),
  };
  if (actor) queryParams.actor = actor;
  if (objectType) queryParams.object_type = objectType;
  if (action) queryParams.action = action;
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
    queryKey: ["audit-logs", queryParams],
    queryFn: () => fetchAuditLogs(queryParams),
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
    actor?: string;
    objectType?: string;
    action?: string;
    dateFrom?: string;
    dateTo?: string;
  }) => {
    const next = new URLSearchParams(searchParams);
    if (updates.actor !== undefined) {
      if (updates.actor) next.set("actor", updates.actor);
      else next.delete("actor");
    }
    if (updates.objectType !== undefined) {
      if (updates.objectType) next.set("object_type", updates.objectType);
      else next.delete("object_type");
    }
    if (updates.action !== undefined) {
      if (updates.action) next.set("action", updates.action);
      else next.delete("action");
    }
    if (updates.dateFrom !== undefined) {
      if (updates.dateFrom) next.set("date_from", updates.dateFrom);
      else next.delete("date_from");
    }
    if (updates.dateTo !== undefined) {
      if (updates.dateTo) next.set("date_to", updates.dateTo);
      else next.delete("date_to");
    }
    // Reset to page 1 on filter modification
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
            <ShieldCheck className="h-6 w-6 text-slate-700" />
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">Audit Trail</h1>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Immutable, append-only activity log for all system mutations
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
            <span>{(error as Error)?.message || "Failed to load audit logs."}</span>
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
      <AuditFilters
        actor={actor}
        objectType={objectType}
        action={action}
        dateFrom={dateFrom}
        dateTo={dateTo}
        onChange={handleFilterChange}
        onClear={handleClearFilters}
      />

      {/* Audit Log Table */}
      <AuditTable
        logs={data?.results || []}
        count={data?.count || 0}
        page={page}
        pageSize={pageSize}
        isLoading={isLoading || isManualRefreshing}
        onPageChange={handlePageChange}
        onPageSizeChange={handlePageSizeChange}
        onSelectLog={setSelectedLog}
      />

      {/* Before/After Diff Modal */}
      <AuditDiffModal log={selectedLog} onClose={() => setSelectedLog(null)} />
    </main>
  );
}
