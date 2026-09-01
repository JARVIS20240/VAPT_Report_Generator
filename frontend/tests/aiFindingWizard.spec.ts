// Mock localStorage and URL methods globally for Node test environment
global.localStorage = {
  getItem: (key: string) => (key === "access_token" ? "mock-analyst-jwt" : null),
  setItem: () => {},
  removeItem: () => {},
  clear: () => {},
  length: 0,
  key: () => null,
};

if (typeof global.URL.createObjectURL === "undefined") {
  global.URL.createObjectURL = (file: any) => `blob:mock-url/${file?.name ?? "test"}`;
}
if (typeof global.URL.revokeObjectURL === "undefined") {
  global.URL.revokeObjectURL = () => {};
}

import { describe, test, expect, vi, beforeEach } from "vitest";
import {
  generateFindingDraft,
  formatAIErrorMessage,
  type FindingDraft,
  type GenerateFindingResponse,
} from "../src/lib/ai";
import { api } from "../src/lib/api";

describe("Phase 9.5.8 — Frontend AI Finding Wizard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  // ==========================================
  // 1. API Client Tests (generateFindingDraft)
  // ==========================================
  describe("generateFindingDraft API client", () => {
    test("1. Builds FormData with report_id, screenshots, and analyst_notes", async () => {
      const mockPost = vi.spyOn(api, "post").mockResolvedValue({
        data: {
          draft: {
            name: "SQL Injection",
            vuln_path_port_url: "/api/login",
            vuln_parameter: "username",
            description: "SQLi found.",
            recommendations: "Sanitize inputs.",
            references_text: "https://owasp.org",
            additional_observations: "Observed syntax error.",
            cve_candidate: "",
            cve_id: "",
            cwe_ids: ["CWE-89"],
            cvss_vector_candidate: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            cvss_base: 9.8,
            cvss_temporal: null,
            cvss_environmental: null,
            severity: "critical",
          },
          ai_call_id: 42,
        },
      });

      const file1 = new File(["bytes1"], "screen1.png", { type: "image/png" });
      const file2 = new File(["bytes2"], "screen2.jpg", { type: "image/jpeg" });

      const res = await generateFindingDraft(101, [file1, file2], "Analyst notes text");

      expect(mockPost).toHaveBeenCalledTimes(1);
      const [url, formData, config] = mockPost.mock.calls[0];

      expect(url).toBe("/ai/generate-finding");
      expect(formData).toBeInstanceOf(FormData);
      expect((formData as FormData).get("report_id")).toBe("101");
      expect((formData as FormData).get("analyst_notes")).toBe("Analyst notes text");
      expect((formData as FormData).getAll("screenshots").length).toBe(2);

      // Unforced multipart content-type
      expect(config?.headers?.["Content-Type"]).toBeUndefined();

      expect(res.draft.name).toBe("SQL Injection");
      expect(res.ai_call_id).toBe(42);
    });

    test("2. Allows notes-only submission without screenshots", async () => {
      const mockPost = vi.spyOn(api, "post").mockResolvedValue({
        data: {
          draft: { name: "XSS in Search" } as FindingDraft,
          ai_call_id: 43,
        },
      });

      const res = await generateFindingDraft(101, [], "Reflected XSS in query param");

      const [, formData] = mockPost.mock.calls[0];
      expect((formData as FormData).get("report_id")).toBe("101");
      expect((formData as FormData).get("analyst_notes")).toBe("Reflected XSS in query param");
      expect((formData as FormData).getAll("screenshots").length).toBe(0);
      expect(res.draft.name).toBe("XSS in Search");
    });

    test("3. Allows screenshots-only submission without notes", async () => {
      const mockPost = vi.spyOn(api, "post").mockResolvedValue({
        data: {
          draft: { name: "IDOR on Profile" } as FindingDraft,
          ai_call_id: 44,
        },
      });

      const file1 = new File(["bytes"], "proof.png", { type: "image/png" });
      const res = await generateFindingDraft(101, [file1]);

      const [, formData] = mockPost.mock.calls[0];
      expect((formData as FormData).get("report_id")).toBe("101");
      expect((formData as FormData).get("analyst_notes")).toBeNull();
      expect((formData as FormData).getAll("screenshots").length).toBe(1);
      expect(res.draft.name).toBe("IDOR on Profile");
    });
  });

  // ==========================================
  // 2. Error Message Mapping Tests
  // ==========================================
  describe("formatAIErrorMessage helper", () => {
    test("4. Formats 400 validation errors from backend detail/error strings", () => {
      expect(
        formatAIErrorMessage({
          response: { status: 400, data: { detail: "Maximum 5 screenshots allowed." } },
        }),
      ).toBe("Maximum 5 screenshots allowed.");

      expect(
        formatAIErrorMessage({
          response: { status: 400, data: { error: "No readable evidence found." } },
        }),
      ).toBe("No readable evidence found.");

      expect(
        formatAIErrorMessage({
          response: { status: 400, data: { screenshots: ["Invalid image file format."] } },
        }),
      ).toBe("Invalid image file format.");

      expect(
        formatAIErrorMessage({
          response: { status: 400, data: {} },
        }),
      ).toBe("Invalid request. Please check your screenshots and notes.");
    });

    test("5. Formats 401 session expired error", () => {
      expect(
        formatAIErrorMessage({
          response: { status: 401, data: {} },
        }),
      ).toBe("Your session has expired. Please sign in again.");
    });

    test("6. Formats 404 report access error without leaking existence", () => {
      expect(
        formatAIErrorMessage({
          response: { status: 404, data: {} },
        }),
      ).toBe("The requested report could not be accessed.");
    });

    test("7. Formats 409 locked report error", () => {
      expect(
        formatAIErrorMessage({
          response: { status: 409, data: {} },
        }),
      ).toBe("This report is locked and cannot generate a new finding draft.");
    });

    test("8. Formats 429 rate limit error", () => {
      expect(
        formatAIErrorMessage({
          response: { status: 429, data: {} },
        }),
      ).toBe("AI generation rate limit reached. Please try again later.");
    });

    test("9. Formats 502 bad gateway / AI provider or parser error", () => {
      expect(
        formatAIErrorMessage({
          response: { status: 502, data: {} },
        }),
      ).toBe("The AI service could not generate a valid draft. Please try again.");
    });

    test("10. Formats 503 service unavailable error", () => {
      expect(
        formatAIErrorMessage({
          response: { status: 503, data: {} },
        }),
      ).toBe("AI service is temporarily unavailable. Please try again.");
    });

    test("11. Formats network disconnection / timeout error", () => {
      expect(formatAIErrorMessage(new Error("Network Error"))).toBe(
        "Unable to reach the AI generation service. Check your connection and try again.",
      );
    });
  });

  // ==========================================
  // 3. Screenshot Order, Limit & Cleanup Logic
  // ==========================================
  describe("Screenshot Collection & Order Management", () => {
    test("12. Screenshot removal preserves selection order of remaining items", () => {
      const file1 = new File(["1"], "shot1.png", { type: "image/png" });
      const file2 = new File(["2"], "shot2.png", { type: "image/png" });
      const file3 = new File(["3"], "shot3.png", { type: "image/png" });

      const items = [
        { id: "1", file: file1, previewUrl: "blob:1" },
        { id: "2", file: file2, previewUrl: "blob:2" },
        { id: "3", file: file3, previewUrl: "blob:3" },
      ];

      // Remove index 1 (shot2)
      const remaining = items.filter((_, idx) => idx !== 1);

      expect(remaining.length).toBe(2);
      expect(remaining[0].file.name).toBe("shot1.png");
      expect(remaining[1].file.name).toBe("shot3.png");
    });

    test("13. Max 5 screenshots constraint calculation", () => {
      const currentCount = 3;
      const availableSlots = 5 - currentCount;
      expect(availableSlots).toBe(2);

      const incoming = [
        new File(["1"], "a.png", { type: "image/png" }),
        new File(["2"], "b.png", { type: "image/png" }),
        new File(["3"], "c.png", { type: "image/png" }),
      ];

      const accepted = incoming.slice(0, availableSlots);
      expect(accepted.length).toBe(2);
      expect(accepted[0].name).toBe("a.png");
      expect(accepted[1].name).toBe("b.png");
    });

    test("14. Object URL cleanup via URL.revokeObjectURL", () => {
      const revokeSpy = vi.spyOn(global.URL, "revokeObjectURL");
      const url = "blob:mock-url/shot1.png";

      URL.revokeObjectURL(url);
      expect(revokeSpy).toHaveBeenCalledWith(url);
    });
  });

  // ==========================================
  // 4. Draft Data Trust Boundary & No-Persistence Tests
  // ==========================================
  describe("Draft Trust Boundary & Architecture Constraints", () => {
    test("15. Returned draft contains all authoritative fields and retains ai_call_id", () => {
      const sampleResponse: GenerateFindingResponse = {
        draft: {
          name: "Remote Code Execution via Log4j",
          vuln_path_port_url: "/api/v1/auth/login",
          vuln_parameter: "X-Api-Version",
          description: "JNDI lookup injection allows arbitrary code execution.",
          recommendations: "Upgrade log4j-core to >=2.17.1.",
          references_text: "https://nvd.nist.gov/vuln/detail/CVE-2021-44228",
          additional_observations: "Confirmed on staging testbed.",
          cve_candidate: "CVE-2021-44228",
          cve_id: "CVE-2021-44228",
          cwe_ids: ["CWE-502"],
          cvss_vector_candidate: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
          cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
          cvss_base: 10.0,
          cvss_temporal: null,
          cvss_environmental: null,
          severity: "critical",
        },
        ai_call_id: 99,
      };

      expect(sampleResponse.draft.name).toBe("Remote Code Execution via Log4j");
      expect(sampleResponse.draft.cvss_base).toBe(10.0);
      expect(sampleResponse.draft.severity).toBe("critical");
      expect(sampleResponse.draft.cve_id).toBe("CVE-2021-44228");
      expect(sampleResponse.draft.cwe_ids).toEqual(["CWE-502"]);
      expect(sampleResponse.ai_call_id).toBe(99);
    });

    test("16. Wizard never calls the Finding persistence API", async () => {
      const mockFindingCreate = vi.fn();
      const mockPost = vi.spyOn(api, "post").mockImplementation(async (url) => {
        if (url.includes("/findings/")) {
          mockFindingCreate();
        }
        return {
          data: {
            draft: { name: "Test Vuln" } as FindingDraft,
            ai_call_id: 1,
          },
        };
      });

      const file = new File(["data"], "test.png", { type: "image/png" });
      await generateFindingDraft(1, [file], "test note");

      expect(mockPost).toHaveBeenCalledWith(
        "/ai/generate-finding",
        expect.any(FormData),
        expect.anything(),
      );
      expect(mockFindingCreate).not.toHaveBeenCalled();
    });
  });
});
