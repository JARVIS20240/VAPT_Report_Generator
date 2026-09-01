import { useEffect, useMemo, useState, useRef, type FormEvent } from "react";
import { AxiosError } from "axios";
import { useBlocker } from "react-router-dom";
import { Sparkles } from "lucide-react";

import { SeverityBadge } from "@/components/SeverityBadge";
import { useNotification } from "@/lib/notifications";
import type {
  FindingRecord,
  FindingWritePayload,
  Severity,
  FindingStatus,
} from "@/lib/types";
import { CvssCalculator } from "@/components/CvssCalculator";
import { AIAssist } from "@/components/AIAssist";

import {
  fetchCveEnrichment,
  fetchEpssEnrichment,
  applyNonDestructiveMerge,
  type FormFields,
} from "./FindingForm/enrichment";

type SubmitFn = (payload: FindingWritePayload, screenshots?: File[]) => Promise<unknown>;

interface FindingFormProps {
  initial?: FindingRecord | Partial<FindingRecord>;
  isAiDraft?: boolean;
  aiScreenshots?: File[];
  submitting: boolean;
  error: unknown;
  disabled?: boolean;
  submitLabel: string;
  onSubmit: SubmitFn;
  vulnerableLocation?: string;
}

const SEVERITY_OPTIONS: { value: Severity | ""; label: string }[] = [
  { value: "", label: "(use derived)" },
  { value: "info", label: "Info" },
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
  { value: "critical", label: "Critical" },
];

const STATUS_OPTIONS: { value: FindingStatus; label: string }[] = [
  { value: "open", label: "Open" },
  { value: "confirmed", label: "Confirmed" },
  { value: "remediated", label: "Remediated" },
  { value: "risk_accepted", label: "Risk Accepted" },
  { value: "false_positive", label: "False Positive" },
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
  isAiDraft = false,
  aiScreenshots,
  submitting,
  error,
  disabled = false,
  submitLabel,
  onSubmit,
  vulnerableLocation = "",
}: FindingFormProps) {
  const [name, setName] = useState(initial?.name ?? "");
  const [status, setStatus] = useState<FindingStatus>(initial?.status ?? "open");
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
  const [cwes, setCwes] = useState(
    initial?.cwe_ids
      ? Array.isArray(initial.cwe_ids)
        ? initial.cwe_ids.join(", ")
        : String(initial.cwe_ids)
      : "",
  );
  const [cvssVector, setCvssVector] = useState(initial?.cvss_vector ?? "");
  const [cvssBase, setCvssBase] = useState(
    initial?.cvss_base !== null && initial?.cvss_base !== undefined
      ? String(initial.cvss_base)
      : "",
  );
  const [cvssTemporal, setCvssTemporal] = useState(
    initial?.cvss_temporal !== null && initial?.cvss_temporal !== undefined
      ? String(initial.cvss_temporal)
      : "",
  );
  const [cvssEnv, setCvssEnv] = useState(
    initial?.cvss_environmental !== null && initial?.cvss_environmental !== undefined
      ? String(initial.cvss_environmental)
      : "",
  );
  const [epssScore, setEpssScore] = useState(initial?.epss_score ?? "");
  const [epssPercentile, setEpssPercentile] = useState(initial?.epss_percentile ?? "");

  const [enriching, setEnriching] = useState(false);
  const [enrichError, setEnrichError] = useState<string | null>(null);
  const [enrichWarning, setEnrichWarning] = useState<string | null>(null);

  // Dirty field tracking for overwrite protection
  const [descriptionDirty, setDescriptionDirty] = useState(false);
  const [cvssVectorDirty, setCvssVectorDirty] = useState(false);
  const [cwesDirty, setCwesDirty] = useState(false);

  // Field source tracking
  const [lastEnrichedCveId, setLastEnrichedCveId] = useState<string | null>(null);
  const [autoFilledValues, setAutoFilledValues] = useState<Partial<FormFields>>({});

  // Non-blocking notices for empty NVD/EPSS fields
  const [showNoCweNotice, setShowNoCweNotice] = useState(false);
  const [showNoCvssNotice, setShowNoCvssNotice] = useState(false);
  const [showNoEpssNotice, setShowNoEpssNotice] = useState(false);

  // Refs for tracking async state & initial mounting
  const isInitialSyncRef = useRef(true);
  const inFlightCveRef = useRef<string | null>(null);

  // Saved values baseline state for unsaved-change tracking
  const [savedValues, setSavedValues] = useState(() => ({
    name: initial?.name ?? "",
    status: initial?.status ?? "open",
    severityOverride: initial?.severity_override ?? "",
    path: initial?.vuln_path_port_url ?? "",
    parameter: initial?.vuln_parameter ?? "",
    description: initial?.description ?? "",
    recommendations: initial?.recommendations ?? "",
    referencesText: initial?.references_text ?? "",
    observations: initial?.additional_observations ?? "",
    cveId: initial?.cve_id ?? "",
    cwes: initial?.cwe_ids
      ? Array.isArray(initial.cwe_ids)
        ? initial.cwe_ids.join(", ")
        : String(initial.cwe_ids)
      : "",
    cvssVector: initial?.cvss_vector ?? "",
    cvssBase:
      initial?.cvss_base !== null && initial?.cvss_base !== undefined
        ? String(initial.cvss_base)
        : "",
    cvssTemporal:
      initial?.cvss_temporal !== null && initial?.cvss_temporal !== undefined
        ? String(initial.cvss_temporal)
        : "",
    cvssEnv:
      initial?.cvss_environmental !== null && initial?.cvss_environmental !== undefined
        ? String(initial.cvss_environmental)
        : "",
    epssScore: initial?.epss_score ?? "",
    epssPercentile: initial?.epss_percentile ?? "",
  }));

  const { notify } = useNotification();

  // Reset the initial sync flag on commit
  useEffect(() => {
    isInitialSyncRef.current = false;
  });

  // Re-sync state when `initial` changes (e.g. switching findings or importing draft).
  useEffect(() => {
    if (!initial) return;
    isInitialSyncRef.current = true;
    const initialName = initial.name ?? "";
    const initialStatus = initial.status ?? "open";
    const initialSeverityOverride = initial.severity_override ?? "";
    const initialPath = initial.vuln_path_port_url ?? "";
    const initialParameter = initial.vuln_parameter ?? "";
    const initialDescription = initial.description ?? "";
    const initialRecommendations = initial.recommendations ?? "";
    const initialReferencesText = initial.references_text ?? "";
    const initialObservations = initial.additional_observations ?? "";
    const initialCveId = initial.cve_id ?? "";
    const initialCwes = initial.cwe_ids
      ? Array.isArray(initial.cwe_ids)
        ? initial.cwe_ids.join(", ")
        : String(initial.cwe_ids)
      : "";
    const initialCvssVector = initial.cvss_vector ?? "";
    const initialCvssBase =
      initial.cvss_base !== null && initial.cvss_base !== undefined
        ? String(initial.cvss_base)
        : "";
    const initialCvssTemporal =
      initial.cvss_temporal !== null && initial.cvss_temporal !== undefined
        ? String(initial.cvss_temporal)
        : "";
    const initialCvssEnv =
      initial.cvss_environmental !== null && initial.cvss_environmental !== undefined
        ? String(initial.cvss_environmental)
        : "";
    const initialEpssScore = initial.epss_score ?? "";
    const initialEpssPercentile = initial.epss_percentile ?? "";

    setName(initialName);
    setStatus(initialStatus);
    setSeverityOverride(initialSeverityOverride);
    setPath(initialPath);
    setParameter(initialParameter);
    setDescription(initialDescription);
    setRecommendations(initialRecommendations);
    setReferencesText(initialReferencesText);
    setObservations(initialObservations);
    setCveId(initialCveId);
    setCwes(initialCwes);
    setCvssVector(initialCvssVector);
    setCvssBase(initialCvssBase);
    setCvssTemporal(initialCvssTemporal);
    setCvssEnv(initialCvssEnv);
    setEpssScore(initialEpssScore);
    setEpssPercentile(initialEpssPercentile);
    setEnrichError(null);
    setEnrichWarning(null);

    // Reset dirty flags
    setDescriptionDirty(false);
    setCvssVectorDirty(false);
    setCwesDirty(false);

    // Reset notices
    setShowNoCweNotice(false);
    setShowNoCvssNotice(false);
    setShowNoEpssNotice(false);

    // Sync auto-fill tracking states to current initial values
    setLastEnrichedCveId(initialCveId || null);
    setAutoFilledValues({
      description: initialDescription,
      cvssVector: initialCvssVector,
      cvssBase: initialCvssBase,
      cwes: initialCwes,
    });

    // Reset saved baseline values
    setSavedValues({
      name: initialName,
      status: initialStatus,
      severityOverride: initialSeverityOverride,
      path: initialPath,
      parameter: initialParameter,
      description: initialDescription,
      recommendations: initialRecommendations,
      referencesText: initialReferencesText,
      observations: initialObservations,
      cveId: initialCveId,
      cwes: initialCwes,
      cvssVector: initialCvssVector,
      cvssBase: initialCvssBase,
      cvssTemporal: initialCvssTemporal,
      cvssEnv: initialCvssEnv,
      epssScore: initialEpssScore,
      epssPercentile: initialEpssPercentile,
    });
  }, [initial]);

  // Compute form dirty state comparing against last saved baseline
  const isFormDirty = useMemo(() => {
    if (name !== savedValues.name) return true;
    if (status !== savedValues.status) return true;
    if (severityOverride !== savedValues.severityOverride) return true;
    if (path !== savedValues.path) return true;
    if (parameter !== savedValues.parameter) return true;
    if (description !== savedValues.description) return true;
    if (recommendations !== savedValues.recommendations) return true;
    if (referencesText !== savedValues.referencesText) return true;
    if (observations !== savedValues.observations) return true;
    if (cveId !== savedValues.cveId) return true;
    if (cwes !== savedValues.cwes) return true;

    const normVector = (v: string) => {
      if (!v) return "";
      const t = v.trim();
      return t === "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N" ? "" : t;
    };
    if (normVector(cvssVector) !== normVector(savedValues.cvssVector)) return true;

    if (cvssBase !== savedValues.cvssBase) return true;
    if (cvssTemporal !== savedValues.cvssTemporal) return true;
    if (cvssEnv !== savedValues.cvssEnv) return true;
    if (epssScore !== savedValues.epssScore) return true;
    if (epssPercentile !== savedValues.epssPercentile) return true;

    return false;
  }, [
    name,
    severityOverride,
    path,
    parameter,
    description,
    recommendations,
    referencesText,
    observations,
    cveId,
    cwes,
    cvssVector,
    cvssBase,
    cvssTemporal,
    cvssEnv,
    epssScore,
    epssPercentile,
    status,
    savedValues,
  ]);

  // browser refresh / close protection
  useEffect(() => {
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      if (isFormDirty && !submitting) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [isFormDirty, submitting]);

  // React Router internal route change blocker
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isFormDirty && !submitting && currentLocation.pathname !== nextLocation.pathname
  );

  const derived: Severity = useMemo(() => deriveSeverity(cvssBase || null), [cvssBase]);
  const effective: Severity = severityOverride || derived;

  async function handleCveBlur() {
    const normalizedCve = cveId.trim().toUpperCase();
    if (!normalizedCve) {
      setEnrichError(null);
      setEnrichWarning(null);
      return;
    }

    // Avoid duplicate requests if already fetching or if already enriched with this CVE ID
    if (inFlightCveRef.current === normalizedCve || lastEnrichedCveId === normalizedCve) {
      return;
    }

    inFlightCveRef.current = normalizedCve;
    setEnriching(true);
    setEnrichError(null);
    setEnrichWarning(null);
    setShowNoCweNotice(false);
    setShowNoCvssNotice(false);
    setShowNoEpssNotice(false);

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

      const mergeResult = applyNonDestructiveMerge(
        currentForm,
        cveData,
        autoFilledValues,
        {
          description: descriptionDirty,
          cvssVector: cvssVectorDirty,
          cwes: cwesDirty,
        }
      );

      const nextAutoFilled = { ...autoFilledValues };

      if (mergeResult.updatedFields.description !== undefined) {
        setDescription(mergeResult.updatedFields.description);
        nextAutoFilled.description = mergeResult.updatedFields.description;
      }

      const hasNoCvss = !cveData.cvss_vector && (cveData.cvss_base === undefined || cveData.cvss_base === null);
      if (hasNoCvss) {
        if (!cvssVectorDirty) {
          setCvssVector("");
          setCvssBase("");
          setCvssTemporal("");
          setCvssEnv("");
          nextAutoFilled.cvssVector = "";
          nextAutoFilled.cvssBase = "";
        }
        setShowNoCvssNotice(true);
      } else {
        setShowNoCvssNotice(false);
        if (mergeResult.updatedFields.cvssVector !== undefined) {
          setCvssVector(mergeResult.updatedFields.cvssVector);
          nextAutoFilled.cvssVector = mergeResult.updatedFields.cvssVector;
        }
        if (mergeResult.updatedFields.cvssBase !== undefined) {
          setCvssBase(mergeResult.updatedFields.cvssBase);
          nextAutoFilled.cvssBase = mergeResult.updatedFields.cvssBase;
        }
      }
      if (mergeResult.updatedFields.cwes !== undefined) {
        setCwes(mergeResult.updatedFields.cwes);
        nextAutoFilled.cwes = mergeResult.updatedFields.cwes;
      }

      setAutoFilledValues(nextAutoFilled);
      setLastEnrichedCveId(normalizedCve);

      if (epssData) {
        setEpssScore(String(epssData.score));
        setEpssPercentile(String(epssData.percentile));
        setShowNoEpssNotice(false);
      } else {
        setEpssScore("");
        setEpssPercentile("");
        setShowNoEpssNotice(true);
      }

      const isCveStale = cveData.stale;
      const isEpssStale = epssData ? epssData.stale : false;

      if (isCveStale || isEpssStale) {
        setEnrichWarning("Rate limit hit, returning stale cached enrichment data.");
      }

      // Show CWE notice if enrichment is completed and confirms no useful CWE
      if (cveData.cwes === undefined || cveData.cwes.length === 0) {
        setShowNoCweNotice(true);
      } else {
        setShowNoCweNotice(false);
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
      inFlightCveRef.current = null;
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const payload: FindingWritePayload = {
      name: name.trim(),
      status,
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
      epss_score: epssScore ? epssScore : null,
      epss_percentile: epssPercentile ? epssPercentile : null,
    };

    try {
      await onSubmit(payload, aiScreenshots);
      notify({ type: "success", message: "Changes saved successfully." });

      // Update baseline values on successful save to clear form dirty state
      setSavedValues({
        name: name.trim(),
        status,
        severityOverride,
        path,
        parameter,
        description,
        recommendations,
        referencesText,
        observations,
        cveId: cveId.trim(),
        cwes,
        cvssVector: cvssVector.trim(),
        cvssBase,
        cvssTemporal,
        cvssEnv,
        epssScore,
        epssPercentile,
      });

      // Clear dirty flags
      setDescriptionDirty(false);
      setCvssVectorDirty(false);
      setCwesDirty(false);
    } catch {
      // Keep dirty state on failure
    }
  }

  const errBody = (error as AxiosError<any>)?.response?.data;
  const errMsg = errBody
    ? typeof errBody === "string"
      ? errBody.trim().startsWith("<!DOCTYPE") || errBody.trim().startsWith("<html") || errBody.includes("<body")
        ? "A server error occurred. Please verify your data and try again."
        : errBody
      : Object.entries(errBody as Record<string, string[] | string>)
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
        .join(" • ")
    : null;

  return (
    <>
      <form
      onSubmit={handleSubmit}
      className={disabled ? "pointer-events-none opacity-60" : undefined}
    >
      <fieldset disabled={disabled} className="space-y-6">
        {isAiDraft && (
          <div className="flex items-center gap-2.5 rounded-xl border border-purple-200 bg-purple-50 p-4 text-sm font-medium text-purple-900 shadow-2xs">
            <Sparkles className="h-5 w-5 text-purple-600 shrink-0" />
            <span>AI draft imported — review all fields before creating the finding.</span>
          </div>
        )}
        {aiScreenshots && aiScreenshots.length > 0 && (
          <div className="flex items-center gap-2.5 rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm font-medium text-blue-900 shadow-2xs">
            <Sparkles className="h-5 w-5 text-blue-600 shrink-0" />
            <div>
              <p className="font-semibold">
                AI evidence attached: {aiScreenshots.length} screenshot{aiScreenshots.length === 1 ? "" : "s"}
              </p>
              <p className="text-xs text-blue-700 font-normal">
                These screenshots will be attached to the finding when you click "{submitLabel}".
              </p>
            </div>
          </div>
        )}
        <div className="grid grid-cols-12 gap-4">
          <Field label="Vulnerability name" className="col-span-12">
            <div className="flex flex-col gap-2">
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
              <AIAssist
                feature="suggest-title"
                findingId={initial?.id}
                onKeep={(suggestedTitle) => {
                  // Clean up potential surrounding quotes or extra whitespace
                  const cleaned = suggestedTitle.replace(/^["']|["']$/g, "").trim();
                  setName(cleaned);
                }}
                disabled={disabled}
              />
            </div>
          </Field>

          <Field label="Vulnerable Location (from Report Context)" className="col-span-12">
            <input
              type="text"
              readOnly
              disabled
              value={
                vulnerableLocation === undefined
                  ? "Loading context..."
                  : vulnerableLocation === ""
                  ? "No vulnerable location set in Context tab."
                  : vulnerableLocation
              }
              className="w-full rounded-md border border-slate-200 bg-slate-100 px-3 py-2 text-sm text-slate-500 cursor-not-allowed"
            />
          </Field>

          <Field label="Vulnerable Path / Port / URL" className="col-span-8">
            <input
              value={path}
              onChange={(e) => setPath(e.target.value)}
              placeholder="e.g. /api/v1/users or :8443/login"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>

          <Field label="Parameter" className="col-span-4">
            <input
              value={parameter}
              onChange={(e) => setParameter(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </Field>

          <Field label="Description" className="col-span-12">
            <div className="flex flex-col gap-2">
              <textarea
                value={description}
                onChange={(e) => {
                  setDescription(e.target.value);
                  setDescriptionDirty(true);
                }}
                className="min-h-[120px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
              <AIAssist
                feature="polish-description"
                findingId={initial?.id}
                rawText={description}
                onKeep={(polished) => {
                  setDescription(polished);
                  setDescriptionDirty(true);
                }}
                disabled={disabled}
              />
            </div>
          </Field>

          <Field label="Recommendations" className="col-span-12">
            <div className="flex flex-col gap-2">
              <textarea
                value={recommendations}
                onChange={(e) => setRecommendations(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
              <AIAssist
                feature="recommendations"
                findingId={initial?.id}
                onKeep={(recs) => {
                  setRecommendations(recs);
                }}
                disabled={disabled}
              />
            </div>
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
          <header className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-medium text-slate-900">Severity & scoring</h3>
            <SeverityBadge severity={effective} overridden={Boolean(severityOverride)} />
          </header>

          <div className="mb-6 grid grid-cols-12 gap-3">
            <Field label="Status" className="col-span-12 md:col-span-4">
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as FindingStatus)}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {STATUS_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </Field>

            <Field label="Manual severity override" className="col-span-12 md:col-span-4">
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
          </div>

          <div className="mt-2">
            <CvssCalculator
              initialVector={cvssVector}
              onChange={(vector, base, temporal, environmental) => {
                const isExternal =
                  isInitialSyncRef.current ||
                  enriching ||
                  vector === cvssVector ||
                  vector === autoFilledValues.cvssVector;
                setCvssVector(vector);
                setCvssBase(base.toFixed(1));
                setCvssTemporal(temporal.toFixed(1));
                setCvssEnv(environmental.toFixed(1));
                
                if (!isExternal) {
                  setCvssVectorDirty(true);
                }
              }}
            />
            {showNoCvssNotice && (
              <p className="text-xs text-slate-500 mt-2">
                {cvssVectorDirty
                  ? "No CVSS v3.1 score available from NVD. Manual CVSS score preserved."
                  : "No CVSS v3.1 score available for this CVE."}
              </p>
            )}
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
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault(); // Prevent form submission
                    handleCveBlur();
                  }
                }}
                placeholder="CVE-2024-1234"
                className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
              />
              {enriching && <p className="text-xs text-slate-500 mt-1">Fetching enrichment...</p>}
              {enrichError && <p className="text-xs text-rose-600 mt-1">{enrichError}</p>}
              {enrichWarning && <p className="text-xs text-amber-600 mt-1">{enrichWarning}</p>}
            </Field>
            <Field label="CWE IDs (comma separated)" className="col-span-8">
              <input
                value={cwes}
                onChange={(e) => {
                  setCwes(e.target.value);
                  setCwesDirty(true);
                }}
                placeholder="CWE-79, CWE-352"
                className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
              />
              {showNoCweNotice && !enriching && (
                <p className="text-xs text-slate-500 mt-1">No CWE information available</p>
              )}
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
            {showNoEpssNotice && (
              <div className="col-span-12">
                <p className="text-xs text-slate-500">EPSS not available yet.</p>
              </div>
            )}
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

    {blocker.state === "blocked" && (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
        <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
          <h3 className="text-lg font-semibold text-slate-900">Unsaved Changes</h3>
          <p className="mt-2 text-sm text-slate-600">
            You have unsaved changes. Leave without saving?
          </p>
          <div className="mt-6 flex justify-end gap-3">
            <button
              type="button"
              onClick={() => blocker.reset()}
              className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              Stay on page
            </button>
            <button
              type="button"
              onClick={() => blocker.proceed()}
              className="rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              Leave without saving
            </button>
          </div>
        </div>
      </div>
    )}
  </>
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
