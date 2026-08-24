import { Users } from "lucide-react";
import type { AnalystWorkloadItem } from "@/lib/types";

interface TeamWorkloadTableProps {
  workload: AnalystWorkloadItem[];
  title?: string;
}

export function TeamWorkloadTable({
  workload,
  title = "Team Workload",
}: TeamWorkloadTableProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col">
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2">
          <Users className="h-5 w-5 text-purple-600" />
          <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        </div>
        <span className="text-xs text-slate-400">{workload.length} Analysts</span>
      </div>

      <div className="mt-4 overflow-x-auto">
        {workload.length === 0 ? (
          <div className="flex h-36 flex-col items-center justify-center text-center">
            <Users className="h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm font-medium text-slate-600">No team members found</p>
            <p className="text-xs text-slate-400">Assigned analysts will appear here</p>
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="pb-3 pr-4 font-semibold">Analyst</th>
                <th className="pb-3 px-4 text-center font-semibold">Open Reports</th>
                <th className="pb-3 px-4 text-center font-semibold">Final Reports</th>
                <th className="pb-3 pl-4 text-right font-semibold">Total Reports</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {workload.map((analyst) => (
                <tr key={analyst.analyst_id} className="hover:bg-slate-50/60 transition-colors">
                  <td className="py-3 pr-4 font-medium text-slate-900">
                    {analyst.analyst_name}
                  </td>
                  <td className="py-3 px-4 text-center">
                    <span
                      className={`inline-flex items-center justify-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        analyst.open_reports > 0
                          ? "bg-amber-100 text-amber-800"
                          : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {analyst.open_reports}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-center">
                    <span
                      className={`inline-flex items-center justify-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        analyst.final_reports > 0
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {analyst.final_reports}
                    </span>
                  </td>
                  <td className="py-3 pl-4 text-right font-semibold text-slate-800">
                    {analyst.total_reports}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
