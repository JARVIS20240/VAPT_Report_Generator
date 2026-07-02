import { useState, useRef, useEffect } from "react";
import { api } from "@/lib/api";

type SaveState = "idle" | "typing" | "saving" | "saved" | "error";

interface Props {
  reportId: number;
  value: string;
  onChange: (val: string) => void;
}

export function KeyObservations({ reportId, value, onChange }: Props) {
  const [localValue, setLocalValue] = useState(value);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    setLocalValue(value);
  }, [value]);

  const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const text = e.target.value;
    setLocalValue(text);
    onChange(text);
    setSaveState("typing");

    if (timerRef.current) {
      clearTimeout(timerRef.current);
    }

    timerRef.current = setTimeout(() => {
      setSaveState("saving");
      api
        .put(`/reports/${reportId}/context/draft/`, { key_observations: text })
        .then(() => {
          setSaveState("saved");
          setTimeout(() => {
            setSaveState((prev) => (prev === "saved" ? "idle" : prev));
          }, 3000);
        })
        .catch(() => {
          setSaveState("error");
        });
    }, 2000);
  };

  return (
    <div className="space-y-2">
      <textarea
        rows={8}
        className="w-full rounded-md border-slate-300 shadow-sm focus:border-slate-500 focus:ring-slate-500 sm:text-sm"
        placeholder="Enter key observations here..."
        value={localValue}
        onChange={handleChange}
      />
      <div className="flex justify-end min-h-[20px]">
        {saveState === "typing" && <span className="text-xs text-slate-400">Typing...</span>}
        {saveState === "saving" && <span className="text-xs text-amber-500">Saving draft...</span>}
        {saveState === "saved" && <span className="text-xs text-emerald-500">Draft saved</span>}
        {saveState === "error" && <span className="text-xs text-rose-500">Failed to save draft</span>}
      </div>
    </div>
  );
}
