import { useState, useEffect, useRef, useMemo } from 'react';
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

const ENV_PREFIXES = ['/CR:', '/IR:', '/AR:', '/MAV:', '/MAC:', '/MPR:', '/MUI:', '/MS:', '/MC:', '/MI:', '/MA:'];
const TEMP_PREFIXES = ['/E:', '/RL:', '/RC:'];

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
    return TEMP_PREFIXES.some(m => initialVector.includes(m));
  });

  const [environmentalEnabled, setEnvironmentalEnabled] = useState(() => {
    return ENV_PREFIXES.some(m => initialVector.includes(m));
  });

  const [pasteInput, setPasteInput] = useState('');
  const [pasteError, setPasteError] = useState('');

  // Track the last vector the calculator itself produced, so we can tell
  // whether an initialVector change came from outside (enrichment) or from
  // our own onChange callback echoing back.  Prevents infinite loops.
  const lastEmittedVector = useRef(initialVector);

  // Re-sync internal state when initialVector changes externally
  // (e.g., Phase 5 enrichment fills in a CVE's CVSS vector).
  useEffect(() => {
    // Skip the initial mount — useState already handled it.
    // Skip if the new value is what we last emitted (our own echo).
    if (initialVector === lastEmittedVector.current) return;

    // Record this as the latest external vector regardless of validity
    // so we don't re-fire on the same value.
    lastEmittedVector.current = initialVector;

    // Empty vector — reset to default safe state
    if (!initialVector) {
      setMetrics({ ...DEFAULT_BASE });
      setTemporalEnabled(false);
      setEnvironmentalEnabled(false);
      setPasteError('');
      return;
    }

    try {
      const parsed = parseVector(initialVector);
      setMetrics(parsed);
      setTemporalEnabled(TEMP_PREFIXES.some(m => initialVector.includes(m)));
      setEnvironmentalEnabled(ENV_PREFIXES.some(m => initialVector.includes(m)));
      setPasteError('');
    } catch (err: any) {
      // Invalid external vector — surface the error, keep current metrics.
      setPasteError(err.message || 'Invalid external CVSS vector');
    }
  }, [initialVector]);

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

  // Report changes up to parent, and stamp the ref so our
  // re-sync effect knows this vector came from us (not external).
  useEffect(() => {
    if (onChange && liveVector) {
      const liveMatchesDefault = liveVector === "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N";
      if (!initialVector && liveMatchesDefault) {
        return;
      }
      lastEmittedVector.current = liveVector;
      onChange(liveVector, scores.base, scores.temporal, scores.environmental);
    }
  }, [liveVector, scores, onChange, initialVector]);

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
      
      setTemporalEnabled(TEMP_PREFIXES.some(m => pasteInput.includes(m)));
      setEnvironmentalEnabled(ENV_PREFIXES.some(m => pasteInput.includes(m)));
      
      setPasteInput('');
    } catch (err: any) {
      setPasteError(err.message || 'Invalid CVSS vector');
    }
  };

  // Severity color mappings matching the standard CVSS colors for light theme
  const severityColors: Record<string, string> = {
    critical: 'bg-rose-100 text-rose-800 border border-rose-200',
    high: 'bg-orange-100 text-orange-800 border border-orange-200',
    medium: 'bg-amber-100 text-amber-800 border border-amber-200',
    low: 'bg-sky-100 text-sky-800 border border-sky-200',
    info: 'bg-slate-100 text-slate-700 border border-slate-200',
  };

  const badgeClass = severityColors[scores.baseSeverity] || severityColors.info;

  return (
    <div className="bg-white p-4 md:p-6 rounded-xl border border-slate-200 font-sans text-slate-800">
      <div className="flex flex-col lg:flex-row gap-6">
        
        {/* Left Column: Form Sections */}
        <div className="flex-1">
          <div className="mb-4 space-y-2">
            <label className="text-sm font-semibold text-slate-700">Paste Vector</label>
            <div className="flex space-x-2 items-center">
              <input 
                type="text" 
                placeholder="e.g. CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H" 
                value={pasteInput}
                onChange={e => setPasteInput(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handlePaste()}
                className="flex-1 bg-white border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:border-slate-500 font-mono text-slate-800"
              />
              <button 
                type="button" 
                onClick={handlePaste}
                className="bg-slate-900 hover:bg-slate-800 text-white px-4 py-2 rounded text-sm transition-colors font-medium"
              >
                Apply
              </button>
            </div>
            {pasteError && <p className="text-red-600 text-xs mt-1">{pasteError}</p>}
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
          <div className="bg-white p-5 rounded-lg border border-slate-200 h-full flex flex-col shadow-xs">
            <h2 className="text-lg font-bold border-b border-slate-100 pb-3 mb-4 text-slate-900">CVSS Score</h2>
            
            <div className="flex items-center justify-between mb-6">
              <span className="text-xs font-semibold text-slate-500">Severity (Base)</span>
              <span className={`px-2.5 py-1 rounded text-xs font-bold uppercase tracking-wider border ${badgeClass}`}>
                {scores.baseSeverity}
              </span>
            </div>

            <div className="space-y-3 flex-1">
              <div className="flex justify-between items-center">
                <span className="text-sm font-semibold text-slate-700">Base Score</span>
                <span className="text-3xl font-extrabold text-slate-900">{scores.base.toFixed(1)}</span>
              </div>
              
              {temporalEnabled && (
                <div className="flex justify-between items-center pt-2 border-t border-slate-100">
                  <span className="text-sm font-medium text-slate-500">Temporal Score</span>
                  <span className="text-xl font-bold text-slate-800">{scores.temporal.toFixed(1)}</span>
                </div>
              )}
              
              {environmentalEnabled && (
                <div className="flex justify-between items-center pt-2 border-t border-slate-100">
                  <span className="text-sm font-medium text-slate-500">Environmental Score</span>
                  <span className="text-xl font-bold text-slate-800">{scores.environmental.toFixed(1)}</span>
                </div>
              )}
            </div>

            <div className="mt-6 pt-4 border-t border-slate-100">
              <label className="block text-xs font-semibold text-slate-500 mb-2">Live Vector String</label>
              <div className="bg-slate-50 border border-slate-200 p-3 rounded text-xs font-mono break-all text-slate-700 min-h-[48px] shadow-inner">
                {liveVector || 'Incomplete vector'}
              </div>
            </div>
          </div>
        </div>
        
      </div>
    </div>
  );
}
