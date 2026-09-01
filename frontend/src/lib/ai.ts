import { AxiosError } from "axios";
import { api, getAccessToken } from "./api";
import type { FindingRecord, FindingScreenshotRecord, Severity } from "./types";

export interface FindingDraft {
  name: string;
  vuln_path_port_url: string;
  vuln_parameter: string;
  description: string;
  recommendations: string;
  references_text: string;
  additional_observations: string;
  cve_candidate: string;
  cve_id: string;
  cwe_ids: string[];
  cvss_vector_candidate: string;
  cvss_vector: string;
  cvss_base: number | string | null;
  cvss_temporal: number | string | null;
  cvss_environmental: number | string | null;
  severity: string;
}

export interface GenerateFindingResponse {
  draft: FindingDraft;
  ai_call_id: number;
}

export type AIFeature =
  | "recommendations"
  | "polish-description"
  | "executive-summary"
  | "suggest-title";

export interface StreamCallbacks {
  onChunk: (text: string) => void;
  onDone?: () => void;
  onError?: (error: Error) => void;
}

/**
 * Decodes Server-Sent Events (SSE) from a streaming POST request.
 */
export async function streamSSE(
  endpoint: string,
  body: Record<string, unknown>,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const token = getAccessToken();
  const url = endpoint.startsWith("/") ? `/api${endpoint}` : `/api/${endpoint}`;

  let response: Response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err: any) {
    if (err.name === "AbortError") return;
    const netErr = new Error("Unable to connect to the AI service.");
    callbacks.onError?.(netErr);
    throw netErr;
  }

  if (!response.ok) {
    let errorDetail = "";
    try {
      const errJson = await response.json();
      errorDetail = errJson.detail || errJson.error || JSON.stringify(errJson);
    } catch {
      errorDetail = response.statusText;
    }

    let userMessage = errorDetail;
    if (response.status === 401) {
      userMessage = "Your session has expired. Please log in again.";
    } else if (response.status === 403) {
      userMessage = "You do not have permission to use AI for this item.";
    } else if (response.status === 404) {
      userMessage = "The requested finding/report was not found.";
    } else if (response.status === 429) {
      userMessage = "AI rate limit exceeded. Try again later.";
    } else if (response.status >= 500) {
      userMessage = "AI service is temporarily unavailable. Please try again.";
    }

    const httpErr = new Error(userMessage || `Request failed with status ${response.status}`);
    callbacks.onError?.(httpErr);
    throw httpErr;
  }

  if (!response.body) {
    const err = new Error("No response body received from stream.");
    callbacks.onError?.(err);
    throw err;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      // Keep the trailing potentially incomplete line in buffer
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || !trimmed.startsWith("data: ")) continue;

        const payloadStr = trimmed.slice(6).trim();
        if (payloadStr === "[DONE]") {
          callbacks.onDone?.();
          return;
        }

        try {
          const payload = JSON.parse(payloadStr);
          if (payload.error) {
            const streamErr = new Error(payload.error);
            callbacks.onError?.(streamErr);
            throw streamErr;
          }
          if (payload.text) {
            callbacks.onChunk(payload.text);
          }
          if (payload.done) {
            callbacks.onDone?.();
            return;
          }
        } catch (e: any) {
          if (e.message && !e.message.includes("JSON")) {
            callbacks.onError?.(e);
            throw e;
          }
        }
      }
    }
    callbacks.onDone?.();
  } catch (err: any) {
    if (err.name === "AbortError") return;
    callbacks.onError?.(err);
    throw err;
  }
}

/**
 * Stream remediation recommendations for a finding.
 */
export function streamAIRecommendations(
  findingId: number,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
) {
  return streamSSE(
    "/ai/recommendations",
    { finding_id: findingId },
    callbacks,
    signal,
  );
}

/**
 * Stream polished description prose from raw analyst notes.
 */
export function streamAIPolishDescription(
  findingId: number,
  rawText: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
) {
  return streamSSE(
    "/ai/polish-description",
    { finding_id: findingId, raw_text: rawText },
    callbacks,
    signal,
  );
}

/**
 * Stream executive summary synthesizing all findings in a report.
 */
export function streamAIExecutiveSummary(
  reportId: number,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
) {
  return streamSSE(
    "/ai/executive-summary",
    { report_id: reportId },
    callbacks,
    signal,
  );
}

/**
 * Stream suggested / refined vulnerability name for a finding.
 */
export function streamAISuggestTitle(
  findingId: number,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
) {
  return streamSSE(
    "/ai/suggest-title",
    { finding_id: findingId },
    callbacks,
    signal,
  );
}

/**
 * Generate a finding draft from uploaded screenshots and/or analyst notes.
 * Connects to the backend POST /api/ai/generate-finding endpoint.
 */
export async function generateFindingDraft(
  reportId: number,
  screenshots: File[],
  analystNotes?: string,
): Promise<GenerateFindingResponse> {
  const formData = new FormData();
  formData.append("report_id", String(reportId));
  for (const file of screenshots) {
    formData.append("screenshots", file);
  }
  if (analystNotes && analystNotes.trim()) {
    formData.append("analyst_notes", analystNotes.trim());
  }

  const res = await api.post<GenerateFindingResponse>(
    "/ai/generate-finding",
    formData,
    {
      headers: {
        "Content-Type": undefined,
      },
    },
  );
  return res.data;
}

/**
 * Maps backend HTTP errors into user-readable error messages for the AI Finding Wizard.
 */
export function formatAIErrorMessage(error: any): string {
  if (!error?.response) {
    return "Unable to reach the AI generation service. Check your connection and try again.";
  }
  const status = error.response.status;
  const data = error.response.data;

  if (status === 400) {
    if (typeof data === "string") return data;
    if (data?.detail) return data.detail;
    if (data?.error) return data.error;
    if (data?.screenshots) {
      return Array.isArray(data.screenshots) ? data.screenshots.join(" ") : String(data.screenshots);
    }
    if (data?.report_id) {
      return Array.isArray(data.report_id) ? data.report_id.join(" ") : String(data.report_id);
    }
    return "Invalid request. Please check your screenshots and notes.";
  }
  if (status === 401) {
    return "Your session has expired. Please sign in again.";
  }
  if (status === 404) {
    return "The requested report could not be accessed.";
  }
  if (status === 409) {
    return "This report is locked and cannot generate a new finding draft.";
  }
  if (status === 429) {
    return "AI generation rate limit reached. Please try again later.";
  }
  if (status === 503) {
    return "AI service is temporarily unavailable. Please try again.";
  }
  if (status === 502) {
    return "The AI service could not generate a valid draft. Please try again.";
  }
  return "An unexpected error occurred while generating the finding draft.";
}

/**
 * Deterministically maps a validated FindingDraft candidate to FindingForm values.
 * Zero network requests, zero AI calls, zero database operations.
 */
export function mapFindingDraftToFormValues(draft: FindingDraft): Partial<FindingRecord> {
  return {
    name: draft.name || "",
    status: "open",
    severity: (draft.severity as Severity) || "info",
    severity_override: (draft.severity as Severity) || "",
    vuln_path_port_url: draft.vuln_path_port_url || "",
    vuln_parameter: draft.vuln_parameter || "",
    description: draft.description || "",
    recommendations: draft.recommendations || "",
    references_text: draft.references_text || "",
    additional_observations: draft.additional_observations || "",
    cve_id: draft.cve_id || "",
    cwe_ids: Array.isArray(draft.cwe_ids) ? draft.cwe_ids : [],
    cvss_vector: draft.cvss_vector || "",
    cvss_base:
      draft.cvss_base !== null && draft.cvss_base !== undefined
        ? String(draft.cvss_base)
        : "",
    cvss_temporal:
      draft.cvss_temporal !== null && draft.cvss_temporal !== undefined
        ? String(draft.cvss_temporal)
        : "",
    cvss_environmental:
      draft.cvss_environmental !== null && draft.cvss_environmental !== undefined
        ? String(draft.cvss_environmental)
        : "",
  };
}

/**
 * Uploads a single evidence screenshot to an existing finding using the multipart API.
 */
export async function uploadFindingScreenshot(
  reportId: number,
  findingId: number,
  file: File,
  caption: string = "",
): Promise<FindingScreenshotRecord> {
  const fd = new FormData();
  fd.append("image", file);
  if (caption) {
    fd.append("caption", caption);
  }
  const { data } = await api.post<FindingScreenshotRecord>(
    `/reports/${reportId}/findings/${findingId}/screenshots/`,
    fd,
    { headers: { "Content-Type": undefined } },
  );
  return data;
}

/**
 * Attaches a sequence of accepted AI evidence screenshots to a created finding in exact array order.
 */
export async function attachFindingScreenshots(
  reportId: number,
  findingId: number,
  files: File[],
): Promise<{ attachedCount: number; failedCount: number; errors: unknown[] }> {
  let attachedCount = 0;
  let failedCount = 0;
  const errors: unknown[] = [];

  for (const file of files) {
    try {
      await uploadFindingScreenshot(reportId, findingId, file);
      attachedCount++;
    } catch (err) {
      failedCount++;
      errors.push(err);
    }
  }

  return { attachedCount, failedCount, errors };
}

export interface GenerateCaptionResponse {
  caption: string;
  ai_call_id?: number;
}

export interface GenerateCaptionOptions {
  context?: string;
  reportId?: number;
  findingId?: number;
  screenshotId?: number;
}

/**
 * Generates an AI evidence screenshot caption via POST /api/ai/generate-caption.
 */
export async function generateImageCaption(
  image: File | Blob,
  options?: GenerateCaptionOptions,
): Promise<GenerateCaptionResponse> {
  const fd = new FormData();
  if (image instanceof File) {
    fd.append("image", image, image.name);
  } else {
    fd.append("image", image, "screenshot.png");
  }

  if (options?.context) {
    fd.append("context", options.context);
  }
  if (options?.findingId) {
    fd.append("finding_id", String(options.findingId));
  }
  if (options?.reportId) {
    fd.append("report_id", String(options.reportId));
  }

  const { data } = await api.post<GenerateCaptionResponse>(
    "/ai/generate-caption",
    fd,
    { headers: { "Content-Type": undefined } },
  );

  return data;
}

/**
 * Formats API errors for screenshot caption generation into user-friendly messages.
 */
export function formatCaptionErrorMessage(error: unknown): string {
  const err = error as AxiosError<{ detail?: string; error?: string; image?: string }>;
  const status = err.response?.status;
  const detail = err.response?.data?.detail || err.response?.data?.image || err.response?.data?.error;

  if (status === 400 && detail) {
    return detail;
  }
  if (status === 401) {
    return "Your session has expired. Please log in again.";
  }
  if (status === 404) {
    return "The requested item was not found.";
  }
  if (status === 409) {
    return "This report is locked and cannot generate new captions.";
  }
  if (status === 429) {
    return "AI generation rate limit reached. Please try again later.";
  }
  if (status === 503) {
    return "AI caption service is temporarily unavailable. Please try again.";
  }
  if (status === 502) {
    return detail || "The AI service could not generate a valid caption. Please try again.";
  }
  if (err.message && (err.message.includes("Network Error") || err.code === "ECONNABORTED")) {
    return "Unable to reach the AI service. Check your connection.";
  }
  return detail || "An unexpected error occurred while generating the caption.";
}



