
import { MetricMap, BASE_METRICS } from '../../lib/cvssV31';

interface BaseSectionProps {
  metrics: MetricMap;
  onChange: (key: string, value: string) => void;
}

export function BaseSection({ metrics, onChange }: BaseSectionProps) {
  return (
    <div className="p-4 border border-slate-200 rounded-lg bg-slate-50/50">
      <h3 className="text-sm font-semibold text-slate-800 mb-4 border-b border-slate-200 pb-2">Base Metrics</h3>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 gap-x-6 gap-y-5">
        {BASE_METRICS.map(def => (
          <div key={def.key} className="flex flex-col">
            <span className="text-xs font-semibold text-slate-700 mb-1.5">
              {def.label} <span className="text-slate-400 font-normal">({def.key})</span>
            </span>
            <div className="flex flex-wrap gap-2">
              {def.options.map(opt => {
                const isSelected = metrics[def.key] === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => onChange(def.key, opt.value)}
                    className={`px-2.5 py-1 text-xs font-medium rounded-md border transition-colors ${
                      isSelected 
                        ? 'bg-slate-900 border-slate-900 text-white shadow-sm' 
                        : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50 hover:border-slate-300 hover:text-slate-900'
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
