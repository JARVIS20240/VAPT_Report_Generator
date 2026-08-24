import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Calendar } from "lucide-react";
import type { OverdueReportItem } from "@/lib/types";

interface OverdueReportsCardProps {
  reports: OverdueReportItem[];
  title?: string;
}

export function OverdueReportsCard({
  reports,
  title = "Overdue Reports",
}: OverdueReportsCardProps) {
  return (
    <div className="rounded-xl border border-rose-200/80 bg-white p-6 shadow-xs flex flex-col">
      <div className="flex items-center justify-between border-b border-rose-100 pb-4">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-5 w-5 text-rose-600" />
          <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            reports.length > 0
              ? "bg-rose-100 text-rose-800"
              : "bg-emerald-100 text-emerald-800"
          }`}
        >
          {reports.length} Overdue
        </span>
      </div>

      <div className="mt-4 flex-1">
        {reports.length === 0 ? (
          <div className="flex h-36 flex-col items-center justify-center text-center">
            <div className="h-9 w-9 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-600">
              ✓
            </div>
            <p className="mt-2 text-sm font-medium text-slate-700">No overdue reports</p>
            <p className="text-xs text-slate-400">All assessments are on schedule</p>
          </div>
        ) : (
          <ul className="divide-y divide-rose-50 max-h-80 overflow-y-auto">
            {reports.map((report) => (
              <li key={report.id}>
                <Link
                  to={`/reports/${report.id}`}
                  className="group flex items-center justify-between py-3 px-1 transition-colors hover:bg-rose-50/50 rounded-lg"
                >
                  <div className="min-w-0 pr-3">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-medium text-slate-900 group-hover:text-rose-600">
                        {report.title}
                      </span>
                      <span className="inline-flex items-center rounded-xs bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-rose-800">
                        {report.days_overdue}d overdue
                      </span>
                    </div>
                    <div className="flex items-center gap-3 mt-1 text-xs text-slate-500">
                      <span className="font-mono text-slate-400">{report.report_code}</span>
                      <span>•</span>
                      <span className="truncate">{report.project_name}</span>
                      {report.test_end && (
                        <>
                          <span>•</span>
                          <span className="inline-flex items-center gap-1 text-rose-700 font-medium">
                            <Calendar className="h-3 w-3" />
                            Target ended {report.test_end}
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                  <ArrowRight className="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-1 group-hover:text-rose-600" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
