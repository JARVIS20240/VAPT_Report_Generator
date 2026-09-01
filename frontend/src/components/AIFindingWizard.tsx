import { useState, useRef, useEffect, type ChangeEvent, type DragEvent } from "react";
import { Sparkles, Upload, Trash2, Loader2, AlertCircle, X, ArrowLeft, CheckCircle2, ShieldAlert } from "lucide-react";
import { generateFindingDraft, formatAIErrorMessage, type FindingDraft } from "@/lib/ai";
import { SeverityBadge } from "@/components/SeverityBadge";
import type { Severity } from "@/lib/types";

export interface AIFindingWizardProps {
  reportId: number;
  isOpen: boolean;
  onClose: () => void;
  onDraftGenerated?: (draft: FindingDraft, aiCallId: number) => void;
  onUseDraft?: (draft: FindingDraft, screenshots: File[]) => void;
}

interface ScreenshotItem {
  id: string;
  file: File;
  previewUrl: string;
}

export function AIFindingWizard({
  reportId,
  isOpen,
  onClose,
  onDraftGenerated,
  onUseDraft,
}: AIFindingWizardProps) {
  const [stage, setStage] = useState<"input" | "review">("input");
  const [screenshots, setScreenshots] = useState<ScreenshotItem[]>([]);
  const [analystNotes, setAnalystNotes] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [draft, setDraft] = useState<FindingDraft | null>(null);
  const [aiCallId, setAiCallId] = useState<number | null>(null);
  const [isDragActive, setIsDragActive] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Clean up object URLs when items are removed or modal unmounts
  const cleanupPreviews = (items: ScreenshotItem[]) => {
    items.forEach((item) => {
      try {
        URL.revokeObjectURL(item.previewUrl);
      } catch {
        // Ignore errors during URL revocation
      }
    });
  };

  useEffect(() => {
    return () => {
      cleanupPreviews(screenshots);
    };
  }, [screenshots]);

  // Reset or initialize state when modal opens/closes
  const handleClose = () => {
    if (isGenerating) return;
    cleanupPreviews(screenshots);
    setScreenshots([]);
    setAnalystNotes("");
    setDraft(null);
    setAiCallId(null);
    setErrorMessage(null);
    setIsDragActive(false);
    setStage("input");
    onClose();
  };

  const addFiles = (incomingFiles: File[]) => {
    if (incomingFiles.length === 0) return;
    setErrorMessage(null);

    const availableSlots = 5 - screenshots.length;
    if (availableSlots <= 0) {
      setErrorMessage("Maximum 5 screenshots allowed.");
      return;
    }

    if (incomingFiles.length > availableSlots) {
      setErrorMessage("Maximum 5 screenshots allowed.");
    }

    const acceptedFiles = incomingFiles.slice(0, availableSlots);
    const newItems: ScreenshotItem[] = acceptedFiles.map((file, idx) => ({
      id: `${Date.now()}-${idx}-${file.name}`,
      file,
      previewUrl: URL.createObjectURL(file),
    }));

    setScreenshots((prev) => [...prev, ...newItems]);
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || e.target.files.length === 0) return;
    const incomingFiles = Array.from(e.target.files);
    // Reset file input so same file can be selected again if needed
    e.target.value = "";
    addFiles(incomingFiles);
  };

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
    setIsDragActive(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.currentTarget.contains(e.relatedTarget as Node)) return;
    setIsDragActive(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragActive(false);
    const dropped = Array.from(e.dataTransfer.files);
    addFiles(dropped);
  };

  const handleRemoveScreenshot = (indexToRemove: number) => {
    setErrorMessage(null);
    setScreenshots((prev) => {
      const target = prev[indexToRemove];
      if (target) {
        try {
          URL.revokeObjectURL(target.previewUrl);
        } catch {
          // ignore
        }
      }
      return prev.filter((_, idx) => idx !== indexToRemove);
    });
  };

  const handleGenerate = async () => {
    if (isGenerating) return;
    setErrorMessage(null);

    const trimmedNotes = analystNotes.trim();
    if (screenshots.length === 0 && !trimmedNotes) {
      setErrorMessage("Add at least one screenshot or provide analyst notes.");
      return;
    }

    if (screenshots.length > 5) {
      setErrorMessage("Maximum 5 screenshots allowed.");
      return;
    }

    setIsGenerating(true);

    try {
      const rawFiles = screenshots.map((s) => s.file);
      const res = await generateFindingDraft(reportId, rawFiles, trimmedNotes);

      setDraft(res.draft);
      setAiCallId(res.ai_call_id);
      onDraftGenerated?.(res.draft, res.ai_call_id);
      setStage("review");
    } catch (err: any) {
      setErrorMessage(formatAIErrorMessage(err));
    } finally {
      setIsGenerating(false);
    }
  };

  const handleEditAndRegenerate = () => {
    setStage("input");
    setErrorMessage(null);
  };

  const handleUseDraft = (draftToUse: FindingDraft) => {
    const acceptedFiles = screenshots.map((s) => s.file);
    onUseDraft?.(draftToUse, acceptedFiles);
    handleClose();
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ai-wizard-title"
      data-ai-call-id={aiCallId ?? undefined}
    >
      <div className="w-full max-w-3xl max-h-[90vh] flex flex-col rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden my-auto">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/80 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-purple-100 text-purple-700">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h3 id="ai-wizard-title" className="text-base font-semibold text-slate-900">
                AI Finding Wizard
              </h3>
              <p className="text-xs text-slate-500">
                {stage === "input"
                  ? "Generate a finding draft from evidence screenshots and analyst notes"
                  : "Review generated finding draft candidate"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleClose}
            disabled={isGenerating}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 disabled:opacity-50 transition-colors"
            aria-label="Close wizard"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body Container */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Error Banner */}
          {errorMessage && (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
            >
              <AlertCircle className="h-5 w-5 shrink-0 text-rose-600 mt-0.5" />
              <div className="flex-1 font-medium">{errorMessage}</div>
            </div>
          )}

          {stage === "input" ? (
            /* STAGE 1: INPUT */
            <div className="space-y-6">
              {/* Screenshots Section */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-semibold text-slate-800 flex items-center gap-2">
                    Evidence Screenshots
                    <span className="text-xs font-normal text-slate-500">(up to 5)</span>
                  </label>
                  <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700">
                    {screenshots.length} / 5 screenshots
                  </span>
                </div>

                {/* Dropzone / Upload area */}
                {screenshots.length < 5 && (
                  <div
                    onClick={() => fileInputRef.current?.click()}
                    onDragOver={handleDragOver}
                    onDragLeave={handleDragLeave}
                    onDrop={handleDrop}
                    className={`group relative flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors cursor-pointer ${
                      isDragActive
                        ? "border-purple-500 bg-purple-50"
                        : "border-slate-300 bg-slate-50/50 hover:border-purple-400 hover:bg-purple-50/30"
                    }`}
                  >
                    <input
                      ref={fileInputRef}
                      id="ai-wizard-screenshots"
                      type="file"
                      accept="image/png,image/jpeg,image/jpg"
                      multiple
                      onChange={handleFileChange}
                      className="sr-only"
                    />
                    <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white shadow-xs border border-slate-200 text-slate-600 group-hover:text-purple-600 group-hover:border-purple-200 transition-colors">
                      <Upload className="h-5 w-5" />
                    </div>
                    <p className="mt-2 text-sm font-medium text-slate-700 group-hover:text-purple-700">
                      Click to select or drag &amp; drop screenshots
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      PNG, JPEG up to 5MB each. Local OCR extracts visible text deterministically.
                    </p>
                  </div>
                )}

                {/* Previews List */}
                {screenshots.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-1">
                    {screenshots.map((item, idx) => (
                      <div
                        key={item.id}
                        className="relative group flex flex-col rounded-xl border border-slate-200 bg-white overflow-hidden shadow-xs"
                      >
                        <div className="relative aspect-video w-full bg-slate-100 overflow-hidden">
                          <img
                            src={item.previewUrl}
                            alt={`Screenshot ${idx + 1}`}
                            className="h-full w-full object-cover object-top"
                          />
                          <span className="absolute top-2 left-2 rounded-md bg-slate-900/70 px-2 py-0.5 text-xs font-medium text-white backdrop-blur-xs">
                            Screenshot {idx + 1}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleRemoveScreenshot(idx)}
                            disabled={isGenerating}
                            className="absolute top-2 right-2 rounded-md bg-white/90 p-1.5 text-slate-700 shadow-xs hover:bg-rose-50 hover:text-rose-600 transition-colors"
                            aria-label={`Remove screenshot ${idx + 1}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                        <div className="p-2.5 text-xs text-slate-600 truncate border-t border-slate-100 bg-slate-50/50">
                          <p className="truncate font-medium text-slate-700" title={item.file.name}>
                            {item.file.name}
                          </p>
                          <p className="text-[11px] text-slate-400">
                            {(item.file.size / 1024).toFixed(0)} KB
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Analyst Notes Section */}
              <div className="space-y-2">
                <label
                  htmlFor="ai-wizard-notes"
                  className="block text-sm font-semibold text-slate-800"
                >
                  Analyst Notes{" "}
                  <span className="text-xs font-normal text-slate-500">(optional)</span>
                </label>
                <textarea
                  id="ai-wizard-notes"
                  rows={4}
                  value={analystNotes}
                  onChange={(e) => setAnalystNotes(e.target.value)}
                  disabled={isGenerating}
                  placeholder="Describe anything you observed that may help identify the vulnerability (e.g., target URL/path, parameter, attack vectors, error messages, or context)..."
                  className="w-full rounded-xl border border-slate-300 p-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-purple-500 focus:ring-2 focus:ring-purple-200 outline-hidden transition-all disabled:bg-slate-100"
                />
                <p className="text-xs text-slate-500">
                  Screenshots and/or analyst notes can be used to generate the draft.
                </p>
              </div>
            </div>
          ) : (
            /* STAGE 2: DRAFT REVIEW */
            draft && (
              <div className="space-y-6">
                {/* Trust Notice */}
                <div className="flex items-center gap-2 rounded-xl bg-purple-50 border border-purple-200 p-3.5 text-xs font-medium text-purple-900">
                  <ShieldAlert className="h-4 w-4 text-purple-600 shrink-0" />
                  <span>
                    AI-generated draft — review before creating the finding. No database record has been created.
                  </span>
                </div>

                {/* Structured Draft Display */}
                <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                  {/* Name & Severity */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-4 border-b border-slate-100">
                    <div className="space-y-1">
                      <span className="text-xs font-mono font-medium text-slate-400 uppercase">Vulnerability Name</span>
                      <h4 className="text-base font-bold text-slate-900">{draft.name || "Untitled Finding"}</h4>
                    </div>
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={draft.severity as Severity} />
                      {draft.cvss_base !== null && draft.cvss_base !== undefined && (
                        <span className="inline-flex items-center rounded-md bg-slate-100 px-2.5 py-1 text-xs font-mono font-semibold text-slate-800">
                          CVSS {String(draft.cvss_base)}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Path & Parameter */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 py-2 border-b border-slate-100">
                    <div>
                      <span className="text-xs font-mono text-slate-400 uppercase block">Vulnerable Location / Path</span>
                      <span className="text-sm font-mono text-slate-800 break-all">
                        {draft.vuln_path_port_url || "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-xs font-mono text-slate-400 uppercase block">Vulnerable Parameter</span>
                      <span className="text-sm font-mono text-slate-800">
                        {draft.vuln_parameter || "—"}
                      </span>
                    </div>
                  </div>

                  {/* CVE / CWE / CVSS Vector */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 py-2 border-b border-slate-100 text-xs">
                    <div>
                      <span className="font-mono text-slate-400 uppercase block">CVE ID</span>
                      <span className="font-medium text-slate-800">{draft.cve_id || "None"}</span>
                    </div>
                    <div>
                      <span className="font-mono text-slate-400 uppercase block">CWE IDs</span>
                      <span className="font-medium text-slate-800">
                        {draft.cwe_ids && draft.cwe_ids.length > 0 ? draft.cwe_ids.join(", ") : "None"}
                      </span>
                    </div>
                    <div>
                      <span className="font-mono text-slate-400 uppercase block">CVSS Vector</span>
                      <span className="font-mono text-[11px] text-slate-700 break-all">
                        {draft.cvss_vector || "None"}
                      </span>
                    </div>
                  </div>

                  {/* Description */}
                  <div className="space-y-1.5 pt-1">
                    <span className="text-xs font-mono font-medium text-slate-400 uppercase">Description</span>
                    <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-800 whitespace-pre-wrap leading-relaxed">
                      {draft.description || "No description provided."}
                    </div>
                  </div>

                  {/* Recommendations */}
                  <div className="space-y-1.5">
                    <span className="text-xs font-mono font-medium text-slate-400 uppercase">Recommendations</span>
                    <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-800 whitespace-pre-wrap leading-relaxed">
                      {draft.recommendations || "No recommendations provided."}
                    </div>
                  </div>

                  {/* References & Observations */}
                  {(draft.references_text || draft.additional_observations) && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-slate-100">
                      {draft.references_text && (
                        <div>
                          <span className="text-xs font-mono text-slate-400 uppercase block mb-1">References</span>
                          <div className="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-700 whitespace-pre-wrap">
                            {draft.references_text}
                          </div>
                        </div>
                      )}
                      {draft.additional_observations && (
                        <div>
                          <span className="text-xs font-mono text-slate-400 uppercase block mb-1">Observations</span>
                          <div className="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-700 whitespace-pre-wrap">
                            {draft.additional_observations}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            )
          )}
        </div>

        {/* Footer Actions */}
        <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50/80 px-6 py-4">
          {stage === "input" ? (
            <>
              <button
                type="button"
                onClick={handleClose}
                disabled={isGenerating}
                className="rounded-xl px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-200 disabled:opacity-50 transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleGenerate}
                disabled={isGenerating}
                className="inline-flex items-center gap-2 rounded-xl bg-purple-600 px-5 py-2.5 text-sm font-semibold text-white shadow-xs hover:bg-purple-700 disabled:opacity-50 transition-all cursor-pointer disabled:cursor-not-allowed"
              >
                {isGenerating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Generating Draft...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    <span>Generate Draft</span>
                  </>
                )}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={handleEditAndRegenerate}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100 transition-colors"
              >
                <ArrowLeft className="h-4 w-4" />
                <span>Edit & Regenerate</span>
              </button>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleClose}
                  className="rounded-xl px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-200 transition-colors"
                >
                  Close
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (draft) {
                      handleUseDraft(draft);
                    }
                  }}
                  className="inline-flex items-center gap-2 rounded-xl bg-purple-600 px-5 py-2.5 text-sm font-semibold text-white shadow-xs hover:bg-purple-700 transition-all cursor-pointer"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  <span>Use Draft in Finding Form</span>
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
