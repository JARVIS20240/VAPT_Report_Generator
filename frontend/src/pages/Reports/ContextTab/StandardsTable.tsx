import { Plus, Trash2 } from "lucide-react";
import { SharedReportContextRecord } from "@/lib/types";

interface Props {
  data: SharedReportContextRecord["standards"];
  onChange: (data: SharedReportContextRecord["standards"]) => void;
}

export function StandardsTable({ data, onChange }: Props) {
  const addRow = () => {
    onChange([...data, { standard: "", version: "", applicability: "" }]);
  };

  const removeRow = (index: number) => {
    const next = [...data];
    next.splice(index, 1);
    onChange(next);
  };

  const updateRow = (index: number, field: "standard" | "version" | "applicability", value: string) => {
    const next = [...data];
    next[index] = { ...next[index], [field]: value };
    onChange(next);
  };

  return (
    <div>
      {data.length === 0 ? (
        <div className="rounded-md border border-dashed border-slate-300 p-4 text-center text-sm text-slate-500">
          No standards added yet.
        </div>
      ) : (
        <div className="space-y-2">
          {data.map((row, i) => (
            <div key={i} className="flex gap-2">
              <input
                type="text"
                placeholder="Standard (e.g. CERT-IN)"
                className="flex-[2] rounded-md border-slate-300 shadow-sm focus:border-slate-500 focus:ring-slate-500 sm:text-sm"
                value={row.standard}
                onChange={(e) => updateRow(i, "standard", e.target.value)}
              />
              <input
                type="text"
                placeholder="Version"
                className="flex-1 rounded-md border-slate-300 shadow-sm focus:border-slate-500 focus:ring-slate-500 sm:text-sm"
                value={row.version}
                onChange={(e) => updateRow(i, "version", e.target.value)}
              />
              <input
                type="text"
                placeholder="Applicability"
                className="flex-[2] rounded-md border-slate-300 shadow-sm focus:border-slate-500 focus:ring-slate-500 sm:text-sm"
                value={row.applicability}
                onChange={(e) => updateRow(i, "applicability", e.target.value)}
              />
              <button
                type="button"
                onClick={() => removeRow(i)}
                className="text-slate-400 hover:text-rose-600"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>
      )}
      <button
        type="button"
        onClick={addRow}
        className="mt-4 flex items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-700"
      >
        <Plus className="h-4 w-4" /> Add Row
      </button>
    </div>
  );
}
