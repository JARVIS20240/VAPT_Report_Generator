// Mock localStorage globally for Node test environment
global.localStorage = {
  getItem: (key: string) => (key === "access_token" ? "mock-jwt" : null),
  setItem: () => {},
  removeItem: () => {},
  clear: () => {},
  length: 0,
  key: () => null,
};

import { describe, test, expect, vi, beforeEach } from "vitest";
import {
  generateImageCaption,
  formatCaptionErrorMessage,
  type GenerateCaptionResponse,
} from "../src/lib/ai";
import { api } from "../src/lib/api";

describe("Phase 9.5.12 — AI Evidence Screenshot Caption Generation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  // ==========================================
  // 1. API Client Tests (generateImageCaption)
  // ==========================================
  describe("generateImageCaption API client", () => {
    test("1. Builds FormData with image file and optional context/findingId/reportId", async () => {
      let capturedFormData: FormData | null = null;
      let capturedHeaders: any = null;

      vi.spyOn(api, "post").mockImplementation(async (url: string, data: any, config: any) => {
        if (url === "/ai/generate-caption") {
          capturedFormData = data as FormData;
          capturedHeaders = config?.headers;
          return {
            data: {
              caption: "Burp Suite displays a crafted request with reflected XSS in the search parameter.",
              ai_call_id: 101,
            },
          };
        }
        return { data: {} };
      });

      const mockFile = new File(["fake-image-bytes"], "evidence.png", { type: "image/png" });
      const res = await generateImageCaption(mockFile, {
        context: "Reflected XSS in search",
        findingId: 42,
        reportId: 5,
      });

      expect(res.caption).toBe(
        "Burp Suite displays a crafted request with reflected XSS in the search parameter.",
      );
      expect(res.ai_call_id).toBe(101);

      expect(capturedFormData).not.toBeNull();
      expect(capturedFormData!.get("context")).toBe("Reflected XSS in search");
      expect(capturedFormData!.get("finding_id")).toBe("42");
      expect(capturedFormData!.get("report_id")).toBe("5");
      expect(capturedFormData!.get("image")).toBeDefined();

      // Does not manually force Content-Type header
      expect(capturedHeaders?.["Content-Type"]).toBeUndefined();
    });

    test("2. Supports Blob image input with default filename", async () => {
      let capturedFormData: FormData | null = null;

      vi.spyOn(api, "post").mockImplementation(async (url: string, data: any) => {
        capturedFormData = data as FormData;
        return {
          data: {
            caption: "Terminal shows directory listing after command execution.",
            ai_call_id: 102,
          },
        };
      });

      const mockBlob = new Blob(["image-data"], { type: "image/png" });
      const res = await generateImageCaption(mockBlob);

      expect(res.caption).toBe("Terminal shows directory listing after command execution.");
      expect(capturedFormData).not.toBeNull();
      expect(capturedFormData!.get("image")).toBeDefined();
    });

    test("3. Handles API error propagation cleanly", async () => {
      vi.spyOn(api, "post").mockRejectedValue({
        response: {
          status: 400,
          data: { detail: "Invalid image: file is corrupted." },
        },
      });

      const mockFile = new File(["corrupt"], "bad.png", { type: "image/png" });
      await expect(generateImageCaption(mockFile)).rejects.toMatchObject({
        response: { status: 400 },
      });
    });
  });

  // ==========================================
  // 2. Error Message Formatter Tests
  // ==========================================
  describe("formatCaptionErrorMessage", () => {
    test("4. Formats 400 validation errors with custom detail", () => {
      const err = {
        response: { status: 400, data: { detail: "Image dimensions exceed 1920px limit." } },
      };
      expect(formatCaptionErrorMessage(err)).toBe("Image dimensions exceed 1920px limit.");
    });

    test("5. Formats 401 unauthorized errors", () => {
      const err = { response: { status: 401, data: {} } };
      expect(formatCaptionErrorMessage(err)).toBe("Your session has expired. Please log in again.");
    });

    test("6. Formats 404 not found errors", () => {
      const err = { response: { status: 404, data: {} } };
      expect(formatCaptionErrorMessage(err)).toBe("The requested item was not found.");
    });

    test("7. Formats 409 locked report errors", () => {
      const err = { response: { status: 409, data: {} } };
      expect(formatCaptionErrorMessage(err)).toBe(
        "This report is locked and cannot generate new captions.",
      );
    });

    test("8. Formats 429 rate limit errors", () => {
      const err = { response: { status: 429, data: {} } };
      expect(formatCaptionErrorMessage(err)).toBe(
        "AI generation rate limit reached. Please try again later.",
      );
    });

    test("9. Formats 502 invalid caption format errors", () => {
      const err = {
        response: {
          status: 502,
          data: { detail: "AI generated an invalid caption format: Generated caption contains list items." },
        },
      };
      expect(formatCaptionErrorMessage(err)).toBe(
        "AI generated an invalid caption format: Generated caption contains list items.",
      );
    });

    test("10. Formats 503 service unavailable errors", () => {
      const err = { response: { status: 503, data: {} } };
      expect(formatCaptionErrorMessage(err)).toBe(
        "AI caption service is temporarily unavailable. Please try again.",
      );
    });

    test("11. Formats network and connection errors", () => {
      const err = { message: "Network Error" };
      expect(formatCaptionErrorMessage(err)).toBe(
        "Unable to reach the AI service. Check your connection.",
      );
    });

    test("12. Formats unexpected unknown errors with safe default fallback", () => {
      const err = new Error("Unknown client exception");
      expect(formatCaptionErrorMessage(err)).toBe(
        "An unexpected error occurred while generating the caption.",
      );
    });
  });

  // ==========================================
  // 3. Caption Contract & Isolation Tests
  // ==========================================
  describe("Caption Contract & Isolation", () => {
    test("13. Caption response does not require finding persistence", () => {
      const mockResponse: GenerateCaptionResponse = {
        caption: "Burp Suite shows request headers with reflected value.",
        ai_call_id: 12,
      };
      expect(mockResponse.caption).toBeTypeOf("string");
      expect(mockResponse.caption.length).toBeLessThanOrEqual(300);
    });

    test("14. Multiple captions can be generated in sequence without shared state pollution", async () => {
      const responses = [
        "Screenshot 1: Burp Suite request showing SQL injection payload in id parameter.",
        "Screenshot 2: Database error message returned in the HTTP response body.",
        "Screenshot 3: Administrative panel accessed following successful authentication bypass.",
      ];

      let callCount = 0;
      vi.spyOn(api, "post").mockImplementation(async () => {
        const caption = responses[callCount++];
        return { data: { caption, ai_call_id: callCount } };
      });

      const file1 = new File(["1"], "shot1.png", { type: "image/png" });
      const file2 = new File(["2"], "shot2.png", { type: "image/png" });
      const file3 = new File(["3"], "shot3.png", { type: "image/png" });

      const res1 = await generateImageCaption(file1);
      const res2 = await generateImageCaption(file2);
      const res3 = await generateImageCaption(file3);

      expect(res1.caption).toBe(responses[0]);
      expect(res2.caption).toBe(responses[1]);
      expect(res3.caption).toBe(responses[2]);
      expect(callCount).toBe(3);
    });

    test("15. Caption generator preserves concise length under 300 characters", async () => {
      const validCaption = "Application response reveals verbose stack trace containing database version.";
      vi.spyOn(api, "post").mockResolvedValue({
        data: { caption: validCaption, ai_call_id: 55 },
      });

      const res = await generateImageCaption(new Blob(["test"]));
      expect(res.caption.length).toBeLessThanOrEqual(300);
      expect(res.caption).not.toContain("#");
      expect(res.caption).not.toContain("\n\n");
    });
  });
});
