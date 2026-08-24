import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import type { SeverityDistribution } from "@/lib/types";

// Standard project severity colors (verified across Phase 3, 4, 7)
export const SEVERITY_COLORS: Record<string, string> = {
  Critical: "#C00000",
  High: "#FF0000",
  Medium: "#FFC000",
  Low: "#00B050",
  Info: "#0070C0",
};

interface SeverityDistributionChartProps {
  distribution?: SeverityDistribution;
  title?: string;
}

export function SeverityDistributionChart({
  distribution = { critical: 0, high: 0, medium: 0, low: 0, info: 0 },
  title = "Finding Severity Distribution",
}: SeverityDistributionChartProps) {
  const chartData = [
    { name: "Critical", count: distribution.critical || 0, color: SEVERITY_COLORS.Critical },
    { name: "High", count: distribution.high || 0, color: SEVERITY_COLORS.High },
    { name: "Medium", count: distribution.medium || 0, color: SEVERITY_COLORS.Medium },
    { name: "Low", count: distribution.low || 0, color: SEVERITY_COLORS.Low },
    { name: "Info", count: distribution.info || 0, color: SEVERITY_COLORS.Info },
  ];

  const totalFindings = chartData.reduce((acc, item) => acc + item.count, 0);

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div>
          <h3 className="text-base font-semibold text-slate-900">{title}</h3>
          <p className="text-xs text-slate-500">Cross-report aggregate by severity tier</p>
        </div>
        <div className="text-right">
          <span className="text-xl font-bold text-slate-900">{totalFindings}</span>
          <span className="ml-1 text-xs text-slate-500">Total Findings</span>
        </div>
      </div>

      <div className="mt-4 h-56 w-full">
        {totalFindings === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="h-10 w-10 rounded-full bg-slate-100 flex items-center justify-center text-slate-400">
              0
            </div>
            <p className="mt-2 text-sm font-medium text-slate-600">No findings recorded</p>
            <p className="text-xs text-slate-400">Findings will appear here as they are added</p>
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 15, right: 10, left: -20, bottom: 0 }}>
              <XAxis
                dataKey="name"
                tickLine={false}
                axisLine={{ stroke: "#e2e8f0" }}
                tick={{ fontSize: 12, fill: "#475569" }}
              />
              <YAxis
                allowDecimals={false}
                axisLine={false}
                tickLine={false}
                tick={{ fontSize: 12, fill: "#94a3b8" }}
              />
              <Tooltip
                formatter={(value: any) => [`${value} findings`, "Count"]}
                contentStyle={{
                  backgroundColor: "#ffffff",
                  borderRadius: "8px",
                  border: "1px solid #cbd5e1",
                  boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)",
                  fontSize: "12px",
                }}
              />
              <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={48}>
                {chartData.map((entry, index) => (
                  <Cell key={`cell-${index}`} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>

      <div className="mt-4 grid grid-cols-5 gap-2 border-t border-slate-100 pt-4">
        {chartData.map((item) => (
          <div
            key={item.name}
            className="flex flex-col items-center justify-center rounded-lg bg-slate-50 p-2 text-center"
          >
            <span
              className="h-2 w-2 rounded-full mb-1"
              style={{ backgroundColor: item.color }}
            />
            <span className="text-xs text-slate-500 font-medium">{item.name}</span>
            <span className="text-sm font-bold text-slate-800">{item.count}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
