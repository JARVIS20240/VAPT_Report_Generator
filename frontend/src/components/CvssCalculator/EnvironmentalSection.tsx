
import { MetricMap, ENVIRONMENTAL_METRICS } from '../../lib/cvssV31';

interface EnvironmentalSectionProps {
  metrics: MetricMap;
  onChange: (key: string, value: string) => void;
  enabled: boolean;
  onEnableChange: (enabled: boolean) => void;
}

export function EnvironmentalSection({ metrics, onChange, enabled, onEnableChange }: EnvironmentalSectionProps) {
  return (
    <div className={`p-4 border rounded-lg transition-colors ${enabled ? 'border-slate-200 bg-slate-50/50 shadow-sm' : 'border-slate-100 bg-slate-50/20'} mt-4`}>
      <div className="flex items-center justify-between">
        <h3 className={`text-sm font-semibold ${enabled ? 'text-slate-800' : 'text-slate-400'}`}>Environmental Metrics</h3>
        <label className="flex items-center space-x-2 cursor-pointer group">
          <input 
            type="checkbox" 
            checked={enabled} 
            onChange={(e) => onEnableChange(e.target.checked)} 
            className="form-checkbox rounded bg-white border-slate-300 text-slate-900 focus:ring-slate-400 focus:ring-offset-white"
          />
          <span className={`text-xs font-semibold ${enabled ? 'text-slate-900' : 'text-slate-400 group-hover:text-slate-600'}`}>
            Enable Environmental
          </span>
        </label>
      </div>
      
      {enabled && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 gap-x-6 gap-y-5 mt-4 pt-4 border-t border-slate-200">
          {ENVIRONMENTAL_METRICS.map(def => (
            <div key={def.key} className="flex flex-col">
              <span className="text-xs font-semibold text-slate-700 mb-1.5">
                {def.label} <span className="text-slate-400 font-normal">({def.key})</span>
              </span>
              <div className="flex flex-wrap gap-2">
                {def.options.map(opt => {
                  const currentValue = metrics[def.key] ?? 'X'; // Default to Not Defined if absent
                  const isSelected = currentValue === opt.value;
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
      )}
    </div>
  );
}
