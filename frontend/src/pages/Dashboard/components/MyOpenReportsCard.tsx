import { Link } from "react-router-dom";
import { FileText, Calendar, ArrowRight } from "lucide-react";
import type { MyOpenReportSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

interface MyOpenReportsCardProps {
  reports: MyOpenReportSummary[];
}

export function MyOpenReportsCard({ reports }: MyOpenReportsCardProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col h-full">
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2">
          <FileText className="h-5 w-5 text-blue-600" />
          <h3 className="text-base font-semibold text-slate-900">My Open Reports</h3>
        </div>
        <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">
          {reports.length} Open
        </span>
      </div>

      <div className="mt-4 flex-1">
        {reports.length === 0 ? (
          <div className="flex h-36 flex-col items-center justify-center text-center">
            <FileText className="h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm font-medium text-slate-600">No open reports</p>
            <p className="text-xs text-slate-400">All reports are completed or none created yet</p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {reports.map((report) => (
              <li key={report.id}>
                <Link
                  to={`/reports/${report.id}`}
                  className="group flex items-center justify-between py-3 px-1 transition-colors hover:bg-slate-50/80 rounded-lg"
                >
                  <div className="min-w-0 pr-3">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-medium text-slate-900 group-hover:text-blue-600">
                        {report.title}
                      </span>
                      <span
                        className={cn(
                          "inline-flex items-center rounded-sm px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
                          report.status === "draft"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-blue-100 text-blue-800",
                        )}
                      >
                        {report.status}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 mt-1 text-xs text-slate-500">
                      <span className="font-mono text-slate-400">{report.report_code}</span>
                      <span>•</span>
                      <span className="truncate">{report.project_name}</span>
                      {report.test_end && (
                        <>
                          <span>•</span>
                          <span className="inline-flex items-center gap-1 text-slate-500">
                            <Calendar className="h-3 w-3" />
                            Due {report.test_end}
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                  <ArrowRight className="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-1 group-hover:text-blue-600" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
