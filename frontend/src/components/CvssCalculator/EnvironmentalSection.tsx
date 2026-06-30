
import { MetricMap, ENVIRONMENTAL_METRICS } from '../../lib/cvssV31';

interface EnvironmentalSectionProps {
  metrics: MetricMap;
  onChange: (key: string, value: string) => void;
  enabled: boolean;
  onEnableChange: (enabled: boolean) => void;
}

export function EnvironmentalSection({ metrics, onChange, enabled, onEnableChange }: EnvironmentalSectionProps) {
  return (
    <div className={`p-4 border rounded-md transition-colors ${enabled ? 'border-gray-700 bg-gray-900 shadow-sm' : 'border-gray-800 bg-gray-900/50'} mt-4`}>
      <div className="flex items-center justify-between">
        <h3 className={`text-lg font-semibold ${enabled ? 'text-gray-100' : 'text-gray-500'}`}>Environmental Metrics</h3>
        <label className="flex items-center space-x-2 cursor-pointer group">
          <input 
            type="checkbox" 
            checked={enabled} 
            onChange={(e) => onEnableChange(e.target.checked)} 
            className="form-checkbox rounded bg-gray-800 border-gray-600 text-blue-600 focus:ring-blue-500 focus:ring-offset-gray-900"
          />
          <span className={`text-sm font-medium ${enabled ? 'text-blue-400' : 'text-gray-500 group-hover:text-gray-400'}`}>
            Enable Environmental
          </span>
        </label>
      </div>
      
      {enabled && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 gap-x-6 gap-y-5 mt-4 pt-4 border-t border-gray-800">
          {ENVIRONMENTAL_METRICS.map(def => (
            <div key={def.key} className="flex flex-col">
              <span className="text-sm font-medium text-gray-300 mb-1.5">
                {def.label} <span className="text-gray-500">({def.key})</span>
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
                      className={`px-3 py-1.5 text-xs font-medium rounded border transition-colors ${
                        isSelected 
                          ? 'bg-blue-600 border-blue-500 text-white shadow' 
                          : 'bg-gray-800 border-gray-700 text-gray-400 hover:bg-gray-700 hover:border-gray-500 hover:text-gray-200'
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
