import { useEffect, useMemo, useState, type FormEvent } from "react";
import { AxiosError } from "axios";

import { SeverityBadge } from "@/components/SeverityBadge";
import { useNotification } from "@/lib/notifications";
import type {
  FindingRecord,
  FindingWritePayload,
  Severity,
} from "@/lib/types";

import {
  fetchCveEnrichment,
  fetchEpssEnrichment,
  applyNonDestructiveMerge,
} from "./FindingForm/enrichment";

type SubmitFn = (payload: FindingWritePayload) => Promise<unknown>;

interface FindingFormProps {
  initial?: FindingRecord;
  submitting: boolean;
  error: unknown;
  disabled?: boolean;
  submitLabel: string;
  onSubmit: SubmitFn;
}

const SEVERITY_OPTIONS: { value: Severity | ""; label: string }[] = [
  { value: "", label: "(use derived)" },
  { value: "info", label: "Info" },
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
  { value: "critical", label: "Critical" },
];

function deriveSeverity(score: string | null): Severity {
  if (!score) return "info";
  const s = parseFloat(score);
  if (Number.isNaN(s)) return "info";
  if (s === 0) return "info";
  if (s < 4.0) return "low";
  if (s < 7.0) return "medium";
  if (s < 9.0) return "high";
  return "critical";
}

export function FindingForm({
  initial,
  submitting,
  error,
  disabled = false,
  submitLabel,
  onSubmit,
}: FindingFormProps) {
  const [name, setName] = useState(initial?.name ?? "");
  const [severityOverride, setSeverityOverride] = useState<Severity | "">(
    initial?.severity_override ?? "",
  );
  const [path, setPath] = useState(initial?.vuln_path_port_url ?? "");
  const [parameter, setParameter] = useState(initial?.vuln_parameter ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [recommendations, setRecommendations] = useState(initial?.recommendations ?? "");
  const [referencesText, setReferencesText] = useState(initial?.references_text ?? "");
  const [observations, setObservations] = useState(initial?.additional_observations ?? "");
  const [cveId, setCveId] = useState(initial?.cve_id ?? "");
  const [cwes, setCwes] = useState(initial?.cwe_ids?.join(", ") ?? "");
  const [cvssVector, setCvssVector] = useState(initial?.cvss_vector ?? "");
  const [cvssBase, setCvssBase] = useState(initial?.cvss_base ?? "");
  const [cvssTemporal, setCvssTemporal] = useState(initial?.cvss_temporal ?? "");
  const [cvssEnv, setCvssEnv] = useState(initial?.cvss_environmental ?? "");
  const [epssScore, setEpssScore] = useState(initial?.epss_score ?? "");
  const [epssPercentile, setEpssPercentile] = useState(initial?.epss_percentile ?? "");

  const [enriching, setEnriching] = useState(false);
  const [enrichError, setEnrichError] = useState<string | null>(null);
  const [enrichWarning, setEnrichWarning] = useState<string | null>(null);

  const { notify } = useNotification();

  // Re-sync state when `initial` changes (e.g. switching findings).
  useEffect(() => {
    if (!initial) return;
    setName(initial.name);
    setSeverityOverride(initial.severity_override);
    setPath(initial.vuln_path_port_url);
    setParameter(initial.vuln_parameter);
    setDescription(initial.description);
    setRecommendations(initial.recommendations);
    setReferencesText(initial.references_text);
    setObservations(initial.additional_observations);
    setCveId(initial.cve_id);
    setCwes(initial.cwe_ids.join(", "));
    setCvssVector(initial.cvss_vector);
    setCvssBase(initial.cvss_base ?? "");
    setCvssTemporal(initial.cvss_temporal ?? "");
    setCvssEnv(initial.cvss_environmental ?? "");
    setEpssScore(initial.epss_score ?? "");
    setEpssPercentile(initial.epss_percentile ?? "");
    setEnrichError(null);
    setEnrichWarning(null);
  }, [initial]);

  const derived: Severity = useMemo(() => deriveSeverity(cvssBase || null), [cvssBase]);
  const effective: Severity = severityOverride || derived;

  async function handleCveBlur() {
    const normalizedCve = cveId.trim().toUpperCase();
    if (!normalizedCve) {
      setEnrichError(null);
      setEnrichWarning(null);
      return;
    }

    setEnriching(true);
    setEnrichError(null);
    setEnrichWarning(null);

    try {
      const [cveData, epssData] = await Promise.all([
        fetchCveEnrichment(normalizedCve),
        fetchEpssEnrichment(normalizedCve).catch(() => null),
      ]);

      const currentForm = {
        description,
        cvssVector,
        cvssBase: String(cvssBase),
        cwes,
      };

      const mergeResult = applyNonDestructiveMerge(currentForm, cveData);

      if (mergeResult.updatedFields.description) {
        setDescription(mergeResult.updatedFields.description);
      }
      if (mergeResult.updatedFields.cvssVector) {
        setCvssVector(mergeResult.updatedFields.cvssVector);
      }
      if (mergeResult.updatedFields.cvssBase) {
        setCvssBase(mergeResult.updatedFields.cvssBase);
      }
      if (mergeResult.updatedFields.cwes) {
        setCwes(mergeResult.updatedFields.cwes);
      }

      if (epssData) {
        setEpssScore(String(epssData.score));
        setEpssPercentile(String(epssData.percentile));
      }

      const isCveStale = cveData.stale;
      const isEpssStale = epssData ? epssData.stale : false;

      if (isCveStale || isEpssStale) {
        setEnrichWarning("Rate limit hit, returning stale cached enrichment data.");
      }

      if (mergeResult.conflicts.length > 0) {
        const conflictFields = mergeResult.conflicts.map((c) => c.field).join(", ");
        notify({
          type: "success",
          message: `Enriched data available but skipped to preserve your edits on: ${conflictFields}.`,
        });
      }
    } catch (err: any) {
      console.error("Enrichment failed", err);
      const status = err?.response?.status;
      if (status === 400) {
        setEnrichError("Invalid CVE format.");
      } else if (status === 404) {
        setEnrichError("CVE ID not found.");
      } else if (status === 503) {
        setEnrichError("Enrichment service unavailable.");
      } else {
        setEnrichError("Failed to fetch enrichment data.");
      }
    } finally {
      setEnriching(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const payload: FindingWritePayload = {
      name: name.trim(),
      severity_override: severityOverride,
      vuln_path_port_url: path,
      vuln_parameter: parameter,
      description,
      recommendations,
      references_text: referencesText,
      additional_observations: observations,
      cve_id: cveId.trim(),
      cwe_ids: cwes
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      cvss_vector: cvssVector.trim(),
      cvss_base: cvssBase ? cvssBase : null,
      cvss_temporal: cvssTemporal ? cvssTemporal : null,
      cvss_environmental: cvssEnv ? cvssEnv : null,
    };
    try {
      await onSubmit(payload);
      notify({ type: "success", message: "Changes saved successfully." });
    } catch {
      // Error handled via props
    }
  }

  const errBody = (error as AxiosError<Record<string, string[] | string>>)?.response?.data;
  const errMsg = errBody
    ? typeof errBody === "string"
      ? errBody
      : Object.entries(errBody)
          .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
          .join(" • ")
    : null;

  return (
    <form
      onSubmit={handleSubmit}
      className={disabled ? "pointer-events-none opacity-60" : undefined}
    >
      <fieldset disabled={disabled} className="space-y-6">
        <div className="grid grid-cols-12 gap-4">
          <Field label="Vulnerability name" className="col-span-12">
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>

          <Field label="Path / port / URL" className="col-span-7">
            <textarea
              value={path}
              onChange={(e) => setPath(e.target.value)}
              className="min-h-[60px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>
          <Field label="Parameter" className="col-span-5">
            <input
              value={parameter}
              onChange={(e) => setParameter(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>

          <Field label="Description" className="col-span-12">
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="min-h-[120px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>

          <Field label="Recommendations" className="col-span-12">
            <textarea
              value={recommendations}
              onChange={(e) => setRecommendations(e.target.value)}
              className="min-h-[120px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>

          <Field label="References" className="col-span-12">
            <textarea
              value={referencesText}
              onChange={(e) => setReferencesText(e.target.value)}
              className="min-h-[80px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              placeholder="One link or citation per line"
            />
          </Field>

          <Field label="Additional observations" className="col-span-12">
            <textarea
              value={observations}
              onChange={(e) => setObservations(e.target.value)}
              className="min-h-[80px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>
        </div>

        <section className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <header className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-slate-900">Severity & scoring</h3>
            <SeverityBadge severity={effective} overridden={Boolean(severityOverride)} />
          </header>
          <div className="mt-3 grid grid-cols-12 gap-3">
            <Field label="Manual severity override" className="col-span-4">
              <select
                value={severityOverride}
                onChange={(e) => setSeverityOverride(e.target.value as Severity | "")}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {SEVERITY_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="CVSS vector (Phase 4 calculator)" className="col-span-8">
              <input
                value={cvssVector}
                onChange={(e) => setCvssVector(e.target.value)}
                placeholder="CVSS:3.1/AV:N/AC:L/…"
                className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
              />
            </Field>
            <Field label="CVSS base" className="col-span-4">
              <input
                value={cvssBase}
                onChange={(e) => setCvssBase(e.target.value)}
                placeholder="0.0–10.0"
                inputMode="decimal"
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </Field>
            <Field label="CVSS temporal" className="col-span-4">
              <input
                value={cvssTemporal}
                onChange={(e) => setCvssTemporal(e.target.value)}
                inputMode="decimal"
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </Field>
            <Field label="CVSS environmental" className="col-span-4">
              <input
                value={cvssEnv}
                onChange={(e) => setCvssEnv(e.target.value)}
                inputMode="decimal"
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </Field>
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <h3 className="text-sm font-medium text-slate-900">References (Phase 5 enrichment)</h3>
          <div className="mt-3 grid grid-cols-12 gap-3">
            <Field label="CVE ID" className="col-span-4">
              <input
                value={cveId}
                onChange={(e) => setCveId(e.target.value)}
                onBlur={handleCveBlur}
                placeholder="CVE-2024-1234"
                className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
              />
              {enriching && <p className="text-xs text-slate-500 mt-1">Enriching...</p>}
              {enrichError && <p className="text-xs text-rose-600 mt-1">{enrichError}</p>}
              {enrichWarning && <p className="text-xs text-amber-600 mt-1">{enrichWarning}</p>}
            </Field>
            <Field label="CWE IDs (comma separated)" className="col-span-8">
              <input
                value={cwes}
                onChange={(e) => setCwes(e.target.value)}
                placeholder="CWE-79, CWE-352"
                className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
              />
            </Field>

            <Field label="EPSS Score" className="col-span-6">
              <input
                readOnly
                disabled
                value={epssScore ? String(epssScore) : ""}
                placeholder="Not fetched"
                className="w-full rounded-md border border-slate-200 bg-slate-100 px-3 py-2 font-mono text-sm text-slate-500 cursor-not-allowed"
              />
            </Field>
            <Field label="EPSS Percentile" className="col-span-6">
              <input
                readOnly
                disabled
                value={epssPercentile ? String(epssPercentile) : ""}
                placeholder="Not fetched"
                className="w-full rounded-md border border-slate-200 bg-slate-100 px-3 py-2 font-mono text-sm text-slate-500 cursor-not-allowed"
              />
            </Field>
          </div>
        </section>

        {errMsg && (
          <p className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700">{errMsg}</p>
        )}

        <div className="flex justify-end gap-2">
          <button
            type="submit"
            disabled={submitting}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {submitting ? "Saving…" : submitLabel}
          </button>
        </div>
      </fieldset>
    </form>
  );
}

function Field({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <label className={className}>
      <span className="mb-1 block text-xs font-medium text-slate-600">{label}</span>
      {children}
    </label>
  );
}
