import { useState, useRef } from "react";
import { Sparkles, Check, X, Loader2, AlertCircle, RefreshCw } from "lucide-react";
import {
  AIFeature,
  streamAIRecommendations,
  streamAIPolishDescription,
  streamAIExecutiveSummary,
  streamAISuggestTitle,
} from "@/lib/ai";

export interface AIAssistProps {
  feature: AIFeature;
  findingId?: number;
  reportId?: number;
  rawText?: string;
  onKeep: (generatedText: string) => void;
  onDiscard?: () => void;
  disabled?: boolean;
  buttonLabel?: string;
  resultTitle?: string;
  className?: string;
  validationCheck?: () => string | null;
}

export type AIAssistState =
  | "idle"
  | "loading"
  | "streaming"
  | "completed"
  | "error"
  | "rate_limited";

export function AIAssist({
  feature,
  findingId,
  reportId,
  rawText,
  onKeep,
  onDiscard,
  disabled = false,
  buttonLabel,
  resultTitle,
  className = "",
  validationCheck,
}: AIAssistProps) {
  const [state, setState] = useState<AIFeature | AIAssistState>("idle");
  const [generatedText, setGeneratedText] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  // Default labels based on feature
  const defaultLabel =
    buttonLabel ||
    (feature === "recommendations"
      ? "Generate Recommendations"
      : feature === "polish-description"
      ? "Polish with AI"
      : feature === "suggest-title"
      ? "Suggest Name with AI"
      : "Generate Executive Summary");

  const defaultTitle =
    resultTitle ||
    (feature === "recommendations"
      ? "AI Generated Recommendations"
      : feature === "polish-description"
      ? "AI Polished Description"
      : feature === "suggest-title"
      ? "AI Suggested Vulnerability Name"
      : "AI Generated Executive Summary");

  const handleStart = async () => {
    // Prevent duplicate requests
    if (state === "loading" || state === "streaming") return;

    // Run optional custom validation
    if (validationCheck) {
      const valErr = validationCheck();
      if (valErr) {
        setErrorMessage(valErr);
        setState("error");
        return;
      }
    }

    // Validate required identifiers
    if (
      feature === "recommendations" ||
      feature === "polish-description" ||
      feature === "suggest-title"
    ) {
      if (!findingId) {
        setErrorMessage("Finding must be saved before AI assistance can be used.");
        setState("error");
        return;
      }
      if (feature === "polish-description" && (!rawText || !rawText.trim())) {
        setErrorMessage("Enter a description before using AI polish.");
        setState("error");
        return;
      }
    } else if (feature === "executive-summary") {
      if (!reportId) {
        setErrorMessage("Report must be saved before AI assistance can be used.");
        setState("error");
        return;
      }
    }

    // Reset state & initiate streaming
    setState("loading");
    setGeneratedText("");
    setErrorMessage(null);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const callbacks = {
        onChunk: (chunk: string) => {
          setState("streaming");
          setGeneratedText((prev) => prev + chunk);
        },
        onDone: () => {
          setState("completed");
        },
        onError: (err: Error) => {
          setErrorMessage(err.message || "AI generation failed.");
          if (err.message?.includes("rate limit")) {
            setState("rate_limited");
          } else {
            setState("error");
          }
        },
      };

      if (feature === "recommendations") {
        await streamAIRecommendations(findingId!, callbacks, controller.signal);
      } else if (feature === "polish-description") {
        await streamAIPolishDescription(findingId!, rawText!.trim(), callbacks, controller.signal);
      } else if (feature === "suggest-title") {
        await streamAISuggestTitle(findingId!, callbacks, controller.signal);
      } else if (feature === "executive-summary") {
        await streamAIExecutiveSummary(reportId!, callbacks, controller.signal);
      }
    } catch (err: any) {
      if (err.name === "AbortError") {
        setState("idle");
        setGeneratedText("");
        return;
      }
      setErrorMessage(err.message || "Failed to communicate with AI provider.");
      if (err.message?.includes("rate limit")) {
        setState("rate_limited");
      } else {
        setState("error");
      }
    }
  };

  const handleCancel = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setState("idle");
    setGeneratedText("");
    setErrorMessage(null);
  };

  const handleKeep = () => {
    onKeep(generatedText);
    setState("idle");
    setGeneratedText("");
    setErrorMessage(null);
  };

  const handleDiscard = () => {
    onDiscard?.();
    setState("idle");
    setGeneratedText("");
    setErrorMessage(null);
  };

  const isGenerating = state === "loading" || state === "streaming";

  return (
    <div className={`space-y-3 ${className}`}>
      {/* Trigger Button */}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={handleStart}
          disabled={disabled || isGenerating}
          aria-label={defaultLabel}
          className="inline-flex items-center gap-1.5 rounded-md border border-indigo-200 bg-indigo-50/70 px-3 py-1.5 text-xs font-medium text-indigo-700 shadow-xs hover:bg-indigo-100 hover:text-indigo-800 disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
        >
          {isGenerating ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
          ) : (
            <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
          )}
          <span>{isGenerating ? "Generating..." : defaultLabel}</span>
        </button>

        {isGenerating && (
          <button
            type="button"
            onClick={handleCancel}
            className="text-xs text-slate-500 hover:text-slate-700 hover:underline"
          >
            Cancel
          </button>
        )}
      </div>

      {/* Error / Rate Limit Banner */}
      {(state === "error" || state === "rate_limited") && errorMessage && (
        <div
          role="alert"
          className={`flex items-start justify-between rounded-lg p-3 text-xs ${
            state === "rate_limited"
              ? "border border-amber-200 bg-amber-50 text-amber-800"
              : "border border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleStart}
              className="font-medium underline hover:no-underline flex items-center gap-1"
            >
              <RefreshCw className="h-3 w-3" /> Retry
            </button>
            <button
              type="button"
              onClick={() => {
                setState("idle");
                setErrorMessage(null);
              }}
              className="text-slate-400 hover:text-slate-600"
              title="Dismiss"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Live Streaming / Preview Card */}
      {(state === "streaming" || state === "loading" || state === "completed") && (
        <div
          className="rounded-lg border border-indigo-100 bg-linear-to-b from-indigo-50/40 to-slate-50 p-4 shadow-sm space-y-3"
          aria-live="polite"
        >
          <div className="flex items-center justify-between border-b border-indigo-100/60 pb-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-600" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-indigo-900">
                {defaultTitle}
              </h4>
            </div>
            {isGenerating && (
              <span className="flex items-center gap-1 text-xs text-indigo-600">
                <Loader2 className="h-3 w-3 animate-spin" />
                AI is generating...
              </span>
            )}
          </div>

          {/* Generated Text Box */}
          <div className="max-h-80 overflow-y-auto whitespace-pre-wrap rounded-md bg-white p-3 text-xs leading-relaxed text-slate-800 font-sans border border-slate-200 shadow-inner">
            {generatedText || (
              <span className="text-slate-400 italic">Waiting for model stream...</span>
            )}
            {isGenerating && (
              <span className="inline-block w-2 h-3.5 ml-0.5 bg-indigo-600 animate-pulse align-middle" />
            )}
          </div>

          {/* Keep / Discard Action Buttons (Only when completed or usable text) */}
          {state === "completed" && (
            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={handleDiscard}
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 shadow-xs hover:bg-slate-50 hover:text-slate-800 transition-colors"
              >
                <X className="h-3.5 w-3.5" />
                Discard
              </button>
              <button
                type="button"
                onClick={handleKeep}
                className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white shadow-xs hover:bg-emerald-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600 transition-colors"
              >
                <Check className="h-3.5 w-3.5" />
                Keep
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
