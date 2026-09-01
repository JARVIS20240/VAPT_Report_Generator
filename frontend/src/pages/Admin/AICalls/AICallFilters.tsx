import { RotateCcw } from "lucide-react";

interface AICallFiltersProps {
  feature: string;
  succeeded: string;
  provider: string;
  findingId: string;
  reportId: string;
  dateFrom: string;
  dateTo: string;
  onFilterChange: (updates: {
    feature?: string;
    succeeded?: string;
    provider?: string;
    findingId?: string;
    reportId?: string;
    dateFrom?: string;
    dateTo?: string;
  }) => void;
  onClear: () => void;
}

export function AICallFilters({
  feature,
  succeeded,
  provider,
  findingId,
  reportId,
  dateFrom,
  dateTo,
  onFilterChange,
  onClear,
}: AICallFiltersProps) {
  const hasActiveFilters = Boolean(
    feature || succeeded || provider || findingId || reportId || dateFrom || dateTo
  );

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-7 gap-3">
        {/* Feature Filter */}
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">Feature</label>
          <select
            value={feature}
            onChange={(e) => onFilterChange({ feature: e.target.value })}
            className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          >
            <option value="">All Features</option>
            <option value="recommendations">Recommendations</option>
            <option value="polish_description">Polish Description</option>
            <option value="executive_summary">Executive Summary</option>
          </select>
        </div>

        {/* Status Filter */}
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">Status</label>
          <select
            value={succeeded}
            onChange={(e) => onFilterChange({ succeeded: e.target.value })}
            className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          >
            <option value="">All Statuses</option>
            <option value="true">Succeeded</option>
            <option value="false">Failed</option>
          </select>
        </div>

        {/* Provider Filter */}
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">Provider</label>
          <select
            value={provider}
            onChange={(e) => onFilterChange({ provider: e.target.value })}
            className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          >
            <option value="">All Providers</option>
            <option value="huggingface">Hugging Face</option>
            <option value="groq">Groq</option>
            <option value="claude">Anthropic Claude</option>
            <option value="gemini">Google Gemini</option>
          </select>
        </div>

        {/* Finding ID */}
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">Finding ID</label>
          <input
            type="number"
            value={findingId}
            onChange={(e) => onFilterChange({ findingId: e.target.value })}
            placeholder="e.g. 20"
            className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          />
        </div>

        {/* Report ID */}
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">Report ID</label>
          <input
            type="number"
            value={reportId}
            onChange={(e) => onFilterChange({ reportId: e.target.value })}
            placeholder="e.g. 5"
            className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          />
        </div>

        {/* From Date */}
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">From</label>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => onFilterChange({ dateFrom: e.target.value })}
            className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          />
        </div>

        {/* To Date */}
        <div>
          <label className="block text-xs font-medium text-slate-700 mb-1">To</label>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => onFilterChange({ dateTo: e.target.value })}
            className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-hidden"
          />
        </div>
      </div>

      {/* Clear Filters Bar */}
      {hasActiveFilters && (
        <div className="mt-3 pt-3 border-t border-slate-100 flex justify-end">
          <button
            type="button"
            onClick={onClear}
            className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Clear all filters
          </button>
        </div>
      )}
    </div>
  );
}
