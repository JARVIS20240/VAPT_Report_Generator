import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface StatCardProps {
  label: string;
  value: number | string;
  subtext?: string;
  icon?: ReactNode;
  variant?: "default" | "primary" | "warning" | "danger" | "success";
  className?: string;
}

export function StatCard({
  label,
  value,
  subtext,
  icon,
  variant = "default",
  className,
}: StatCardProps) {
  const variantStyles = {
    default: "bg-white border-slate-200 text-slate-900",
    primary: "bg-blue-50/60 border-blue-200 text-blue-900",
    warning: "bg-amber-50/60 border-amber-200 text-amber-900",
    danger: "bg-rose-50/60 border-rose-200 text-rose-900",
    success: "bg-emerald-50/60 border-emerald-200 text-emerald-900",
  };

  const iconBgStyles = {
    default: "bg-slate-100 text-slate-600",
    primary: "bg-blue-100 text-blue-700",
    warning: "bg-amber-100 text-amber-700",
    danger: "bg-rose-100 text-rose-700",
    success: "bg-emerald-100 text-emerald-700",
  };

  return (
    <div
      className={cn(
        "flex items-center justify-between rounded-xl border p-5 shadow-xs transition-all",
        variantStyles[variant],
        className,
      )}
    >
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</p>
        <p className="mt-1 text-2xl font-bold tracking-tight">{value}</p>
        {subtext && <p className="mt-1 text-xs text-slate-500">{subtext}</p>}
      </div>
      {icon && (
        <div className={cn("flex h-12 w-12 items-center justify-center rounded-xl", iconBgStyles[variant])}>
          {icon}
        </div>
      )}
    </div>
  );
}
