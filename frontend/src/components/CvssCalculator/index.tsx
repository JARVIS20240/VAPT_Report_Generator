import { useState, useEffect, useMemo } from 'react';
import { 
  MetricMap, 
  parseVector, 
  serializeVector, 
  scoreAll,
} from '../../lib/cvssV31';
import { BaseSection } from './BaseSection';
import { TemporalSection } from './TemporalSection';
import { EnvironmentalSection } from './EnvironmentalSection';

interface CvssCalculatorProps {
  initialVector?: string;
  onChange?: (vector: string, base: number, temporal: number, environmental: number) => void;
}

const DEFAULT_BASE: MetricMap = {
  AV: 'N', AC: 'L', PR: 'N', UI: 'N', S: 'U', C: 'N', I: 'N', A: 'N'
};

export function CvssCalculator({ initialVector = '', onChange }: CvssCalculatorProps) {
  const [metrics, setMetrics] = useState<MetricMap>(() => {
    if (initialVector) {
      try {
        return parseVector(initialVector);
      } catch (e) {
        return { ...DEFAULT_BASE };
      }
    }
    return { ...DEFAULT_BASE };
  });

  const [temporalEnabled, setTemporalEnabled] = useState(() => {
    return initialVector.includes('/E:') || initialVector.includes('/RL:') || initialVector.includes('/RC:');
  });

  const [environmentalEnabled, setEnvironmentalEnabled] = useState(() => {
    // Check if any environmental metrics are present in the initial vector
    const hasEnv = ['/CR:', '/IR:', '/AR:', '/MAV:', '/MAC:', '/MPR:', '/MUI:', '/MS:', '/MC:', '/MI:', '/MA:']
      .some(m => initialVector.includes(m));
    return hasEnv;
  });

  const [pasteInput, setPasteInput] = useState('');
  const [pasteError, setPasteError] = useState('');

  // Derived state
  const liveVector = useMemo(() => {
    try {
      return serializeVector(metrics);
    } catch {
      return '';
    }
  }, [metrics]);

  const scores = useMemo(() => {
    return scoreAll(metrics);
  }, [metrics]);

  // Report changes up to parent
  useEffect(() => {
    if (onChange && liveVector) {
      onChange(liveVector, scores.base, scores.temporal, scores.environmental);
    }
  }, [liveVector, scores, onChange]);

  const handleMetricChange = (key: string, value: string) => {
    setMetrics(prev => {
      const next = { ...prev, [key]: value };
      if (value === 'X') {
        delete next[key];
      }
      return next;
    });
  };

  const handlePaste = () => {
    setPasteError('');
    if (!pasteInput.trim()) return;
    try {
      const parsed = parseVector(pasteInput);
      setMetrics(parsed);
      
      const hasTemp = ['/E:', '/RL:', '/RC:'].some(m => pasteInput.includes(m));
      setTemporalEnabled(hasTemp);
      
      const hasEnv = ['/CR:', '/IR:', '/AR:', '/MAV:', '/MAC:', '/MPR:', '/MUI:', '/MS:', '/MC:', '/MI:', '/MA:']
        .some(m => pasteInput.includes(m));
      setEnvironmentalEnabled(hasEnv);
      
      setPasteInput('');
    } catch (err: any) {
      setPasteError(err.message || 'Invalid CVSS vector');
    }
  };

  // Severity color mappings matching the standard CVSS colors
  const severityColors: Record<string, string> = {
    critical: 'bg-rose-100 text-rose-800 ring-1 ring-rose-200',
    high: 'bg-orange-100 text-orange-800 ring-1 ring-orange-200',
    medium: 'bg-amber-100 text-amber-800 ring-1 ring-amber-200',
    low: 'bg-sky-100 text-sky-800 ring-1 ring-sky-200',
    info: 'bg-slate-100 text-slate-700 ring-1 ring-slate-200',
  };

  const badgeClass = severityColors[scores.baseSeverity] || severityColors.info;

  return (
    <div className="bg-white text-slate-900 p-5 rounded-xl border border-slate-200 shadow-sm font-sans">
      <div className="flex flex-col lg:flex-row gap-6">
        
        {/* Left Column: Form Sections */}
        <div className="flex-1">
          <div className="mb-4 space-y-2">
            <label className="text-sm font-medium text-slate-700">Paste Vector</label>
            <div className="flex space-x-2 items-center">
              <input 
                type="text" 
                placeholder="e.g. CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H" 
                value={pasteInput}
                onChange={e => setPasteInput(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handlePaste()}
                className="flex-1 bg-slate-50 border border-slate-300 text-slate-900 rounded px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-slate-400 focus:border-slate-400 font-mono"
              />
              <button 
                type="button" 
                onClick={handlePaste}
                className="bg-slate-900 hover:bg-slate-800 text-white px-4 py-2 rounded-md text-sm font-medium transition-colors"
              >
                Apply
              </button>
            </div>
            {pasteError && <p className="text-rose-600 text-xs">{pasteError}</p>}
          </div>

          <div className="space-y-4">
            <BaseSection metrics={metrics} onChange={handleMetricChange} />
            
            <TemporalSection 
              metrics={metrics} 
              onChange={handleMetricChange} 
              enabled={temporalEnabled} 
              onEnableChange={setTemporalEnabled} 
            />
            
            <EnvironmentalSection 
              metrics={metrics} 
              onChange={handleMetricChange} 
              enabled={environmentalEnabled} 
              onEnableChange={setEnvironmentalEnabled} 
            />
          </div>
        </div>

        {/* Right Column: Live Output & Scores */}
        <div className="w-full lg:w-80 flex flex-col space-y-4">
          <div className="bg-slate-50 p-5 rounded-xl border border-slate-200 h-full flex flex-col">
            <h2 className="text-lg font-semibold border-b border-slate-200 pb-3 mb-4 text-slate-900">CVSS Score</h2>
            
            <div className="flex items-center justify-between mb-6">
              <span className="text-sm text-slate-500 font-medium">Severity (Base)</span>
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase tracking-wider ${badgeClass}`}>
                {scores.baseSeverity}
              </span>
            </div>

            <div className="space-y-3 flex-1">
              <div className="flex justify-between items-center">
                <span className="text-sm font-medium text-slate-700">Base Score</span>
                <span className="text-2xl font-bold text-slate-900">{scores.base.toFixed(1)}</span>
              </div>
              
              {temporalEnabled && (
                <div className="flex justify-between items-center pt-2 border-t border-slate-200">
                  <span className="text-sm font-medium text-slate-500">Temporal Score</span>
                  <span className="text-xl font-bold text-slate-855">{scores.temporal.toFixed(1)}</span>
                </div>
              )}
              
              {environmentalEnabled && (
                <div className="flex justify-between items-center pt-2 border-t border-slate-200">
                  <span className="text-sm font-medium text-slate-500">Environmental Score</span>
                  <span className="text-xl font-bold text-slate-855">{scores.environmental.toFixed(1)}</span>
                </div>
              )}
            </div>

            <div className="mt-6 pt-4 border-t border-slate-200">
              <label className="block text-xs font-semibold text-slate-500 mb-2">Live Vector String</label>
              <div className="bg-slate-100 border border-slate-200 p-3 rounded-lg text-xs font-mono break-all text-slate-700 min-h-[48px]">
                {liveVector || 'Incomplete vector'}
              </div>
            </div>
          </div>
        </div>
        
      </div>
    </div>
  );
}
