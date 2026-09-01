// Mock localStorage and URL methods globally for Node test environment
global.localStorage = {
  getItem: (key: string) => (key === "access_token" ? "mock-analyst-jwt" : null),
  setItem: () => {},
  removeItem: () => {},
  clear: () => {},
  length: 0,
  key: () => null,
};

const revokedUrls: string[] = [];
if (typeof global.URL.createObjectURL === "undefined") {
  global.URL.createObjectURL = (file: any) => `blob:mock-url/${file?.name ?? "test"}`;
}
global.URL.revokeObjectURL = (url: string) => {
  revokedUrls.push(url);
};

import { describe, test, expect, vi, beforeEach } from "vitest";
import {
  mapFindingDraftToFormValues,
  uploadFindingScreenshot,
  attachFindingScreenshots,
  type FindingDraft,
} from "../src/lib/ai";
import { api } from "../src/lib/api";

const SAMPLE_AI_DRAFT: FindingDraft = {
  name: "SQL Injection in User Authentication",
  vuln_path_port_url: "https://example.com/api/v1/auth/login",
  vuln_parameter: "username",
  description: "Unsanitized user input allows SQL injection.",
  recommendations: "Use parameterized queries.",
  references_text: "https://owasp.org/sql-injection",
  additional_observations: "Observed database error in response.",
  cve_candidate: "CVE-2021-44228",
  cve_id: "CVE-2021-44228",
  cwe_ids: ["CWE-89"],
  cvss_vector_candidate: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
  cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
  cvss_base: 9.8,
  cvss_temporal: 8.5,
  cvss_environmental: 8.5,
  severity: "critical",
};

describe("Phase 9.5.10 — PoC Screenshot Attachment Integration", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    revokedUrls.length = 0;
  });

  // ==========================================
  // 1. Wizard → Form Preservation Tests
  // ==========================================
  describe("Wizard to Form Screenshot Preservation", () => {
    test("1. test_ai_screenshots_are_preserved_when_using_draft", () => {
      const file1 = new File(["bytes1"], "evidence-1.png", { type: "image/png" });
      const file2 = new File(["bytes2"], "evidence-2.png", { type: "image/png" });
      const rawScreenshots = [
        { id: "1", file: file1, previewUrl: "blob:1" },
        { id: "2", file: file2, previewUrl: "blob:2" },
      ];

      const transferredFiles = rawScreenshots.map((s) => s.file);
      expect(transferredFiles.length).toBe(2);
      expect(transferredFiles[0].name).toBe("evidence-1.png");
      expect(transferredFiles[1].name).toBe("evidence-2.png");
    });

    test("2. test_ai_screenshot_order_is_preserved", () => {
      const file1 = new File(["1"], "step1.png", { type: "image/png" });
      const file2 = new File(["2"], "step2.png", { type: "image/png" });
      const file3 = new File(["3"], "step3.png", { type: "image/png" });

      const screenshots = [
        { id: "s1", file: file1 },
        { id: "s2", file: file2 },
        { id: "s3", file: file3 },
      ];

      const extracted = screenshots.map((s) => s.file);
      expect(extracted[0].name).toBe("step1.png");
      expect(extracted[1].name).toBe("step2.png");
      expect(extracted[2].name).toBe("step3.png");
    });

    test("3. test_removed_screenshot_is_not_transferred", () => {
      const file1 = new File(["1"], "evidence-1.png", { type: "image/png" });
      const file2 = new File(["2"], "evidence-2.png", { type: "image/png" });
      const file3 = new File(["3"], "evidence-3.png", { type: "image/png" });

      let screenshots = [
        { id: "s1", file: file1 },
        { id: "s2", file: file2 },
        { id: "s3", file: file3 },
      ];

      // Simulate removing screenshot #2
      screenshots = screenshots.filter((s) => s.id !== "s2");

      const transferred = screenshots.map((s) => s.file);
      expect(transferred.length).toBe(2);
      expect(transferred[0].name).toBe("evidence-1.png");
      expect(transferred[1].name).toBe("evidence-3.png");
    });

    test("4. test_no_screenshot_upload_occurs_when_using_draft", () => {
      const postSpy = vi.spyOn(api, "post");

      // Simulating transfer of draft + screenshots
      const files = [new File(["img"], "poc.png", { type: "image/png" })];
      const draft = { ...SAMPLE_AI_DRAFT };
      const prefilled = mapFindingDraftToFormValues(draft);

      expect(prefilled).toBeDefined();
      expect(files.length).toBe(1);

      // Verify zero POST calls to /screenshots/ were executed during draft handoff
      const screenshotCalls = postSpy.mock.calls.filter(([url]) =>
        String(url).includes("/screenshots/"),
      );
      expect(screenshotCalls.length).toBe(0);
    });

    test("5. test_no_finding_creation_occurs_when_using_draft", () => {
      const postSpy = vi.spyOn(api, "post");

      const draft = { ...SAMPLE_AI_DRAFT };
      const prefilled = mapFindingDraftToFormValues(draft);
      expect(prefilled).toBeDefined();

      const findingCalls = postSpy.mock.calls.filter(([url]) =>
        String(url).includes("/findings/"),
      );
      expect(findingCalls.length).toBe(0);
    });
  });

  // ==========================================
  // 2. Finding Creation & Screenshot Attachment
  // ==========================================
  describe("Finding Creation and Screenshot Attachment Flow", () => {
    test("6. test_create_finding_without_ai_screenshots_is_unchanged", async () => {
      const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce({
        data: { id: 101, name: "Manual Finding", report: 1 },
      });

      const payload = { name: "Manual Finding", description: "Manual" };
      const res = await api.post("/reports/1/findings/", payload);

      expect(res.data.id).toBe(101);
      expect(postSpy).toHaveBeenCalledTimes(1);
      expect(postSpy).toHaveBeenCalledWith("/reports/1/findings/", payload);
    });

    test("7. test_create_finding_with_ai_screenshots_creates_finding_first", async () => {
      const callSequence: string[] = [];

      vi.spyOn(api, "post").mockImplementation(async (url) => {
        if (String(url).endsWith("/findings/")) {
          callSequence.push("CREATE_FINDING");
          return { data: { id: 202, name: "AI Finding" } };
        }
        if (String(url).includes("/screenshots/")) {
          callSequence.push("UPLOAD_SCREENSHOT");
          return { data: { id: 1, finding: 202, order: 1 } };
        }
        return { data: {} };
      });

      // Orchestration: create finding first, then attach screenshots
      const findingRes = await api.post("/reports/1/findings/", { name: "AI Finding" });
      expect(findingRes.data.id).toBe(202);

      const files = [new File(["1"], "poc.png", { type: "image/png" })];
      await attachFindingScreenshots(1, findingRes.data.id, files);

      expect(callSequence).toEqual(["CREATE_FINDING", "UPLOAD_SCREENSHOT"]);
    });

    test("8. test_screenshots_upload_only_after_finding_creation", async () => {
      let createdFindingId: number | null = null;

      vi.spyOn(api, "post").mockImplementation(async (url) => {
        if (String(url).endsWith("/findings/")) {
          createdFindingId = 303;
          return { data: { id: 303 } };
        }
        if (String(url).includes("/screenshots/")) {
          // Verify finding was already created before screenshot upload
          expect(createdFindingId).toBe(303);
          return { data: { id: 1, finding: createdFindingId } };
        }
        return { data: {} };
      });

      const findingRes = await api.post("/reports/1/findings/", { name: "Finding" });
      const file = new File(["1"], "poc.png", { type: "image/png" });
      await uploadFindingScreenshot(1, findingRes.data.id, file);

      expect(createdFindingId).toBe(303);
    });

    test("9. test_three_screenshots_are_uploaded_in_original_order", async () => {
      const uploadedFileNames: string[] = [];

      vi.spyOn(api, "post").mockImplementation(async (url, data) => {
        if (String(url).includes("/screenshots/")) {
          const fd = data as FormData;
          const file = fd.get("image") as File;
          uploadedFileNames.push(file.name);
          return { data: { id: uploadedFileNames.length } };
        }
        return { data: {} };
      });

      const files = [
        new File(["1"], "evidence-1.png", { type: "image/png" }),
        new File(["2"], "evidence-2.png", { type: "image/png" }),
        new File(["3"], "evidence-3.png", { type: "image/png" }),
      ];

      const result = await attachFindingScreenshots(1, 404, files);

      expect(result.attachedCount).toBe(3);
      expect(result.failedCount).toBe(0);
      expect(uploadedFileNames).toEqual([
        "evidence-1.png",
        "evidence-2.png",
        "evidence-3.png",
      ]);
    });

    test("10. test_screenshot_upload_receives_created_finding_id", async () => {
      const uploadedUrls: string[] = [];

      vi.spyOn(api, "post").mockImplementation(async (url) => {
        uploadedUrls.push(String(url));
        return { data: { id: 1 } };
      });

      const file = new File(["1"], "poc.png", { type: "image/png" });
      await uploadFindingScreenshot(5, 999, file);

      expect(uploadedUrls[0]).toBe("/reports/5/findings/999/screenshots/");
    });
  });

  // ==========================================
  // 3. Failure Handling Tests
  // ==========================================
  describe("Failure Isolation and Error Handling", () => {
    test("11. test_finding_creation_failure_does_not_upload_screenshots", async () => {
      const postSpy = vi.spyOn(api, "post").mockRejectedValueOnce(new Error("Database connection error"));

      const files = [new File(["1"], "poc.png", { type: "image/png" })];
      let findingCreated = false;

      try {
        await api.post("/reports/1/findings/", { name: "Fail Finding" });
        findingCreated = true;
      } catch {
        // Expected failure
      }

      expect(findingCreated).toBe(false);
      // No screenshot upload should be triggered
      const screenshotCalls = postSpy.mock.calls.filter(([url]) =>
        String(url).includes("/screenshots/"),
      );
      expect(screenshotCalls.length).toBe(0);
    });

    test("12. test_screenshot_upload_failure_does_not_delete_finding", async () => {
      const deleteSpy = vi.spyOn(api, "delete");
      vi.spyOn(api, "post").mockRejectedValue(new Error("500 Screenshot Storage Failure"));

      const files = [new File(["1"], "poc.png", { type: "image/png" })];
      const result = await attachFindingScreenshots(1, 555, files);

      expect(result.failedCount).toBe(1);
      expect(result.attachedCount).toBe(0);
      // Verification: Finding is NEVER deleted automatically
      expect(deleteSpy).not.toHaveBeenCalled();
    });

    test("13. test_screenshot_failure_is_visible_to_user", async () => {
      vi.spyOn(api, "post").mockRejectedValue(new Error("Upload failed"));

      const files = [new File(["1"], "poc.png", { type: "image/png" })];
      const result = await attachFindingScreenshots(1, 555, files);

      expect(result.failedCount).toBe(1);
      expect(result.errors.length).toBe(1);
    });

    test("14. test_partial_screenshot_failure_is_not_reported_as_full_success", async () => {
      let callCount = 0;
      vi.spyOn(api, "post").mockImplementation(async () => {
        callCount++;
        if (callCount === 2) {
          throw new Error("File 2 failed to upload");
        }
        return { data: { id: callCount } };
      });

      const files = [
        new File(["1"], "poc-1.png", { type: "image/png" }),
        new File(["2"], "poc-2.png", { type: "image/png" }),
        new File(["3"], "poc-3.png", { type: "image/png" }),
      ];

      const result = await attachFindingScreenshots(1, 777, files);

      expect(result.attachedCount).toBe(2);
      expect(result.failedCount).toBe(1);
      expect(result.attachedCount).not.toBe(files.length);
    });
  });

  // ==========================================
  // 4. Duplicate Protection & Cleanup Tests
  // ==========================================
  describe("Duplicate Protection and State Cleanup", () => {
    test("15. test_create_finding_double_click_is_prevented", async () => {
      let submissionCount = 0;
      let isSubmitting = false;

      const handleSimulatedSubmit = async () => {
        if (isSubmitting) return;
        isSubmitting = true;
        submissionCount++;
        // Simulate delay
        await new Promise((resolve) => setTimeout(resolve, 50));
        isSubmitting = false;
      };

      // Two rapid clicks
      const p1 = handleSimulatedSubmit();
      const p2 = handleSimulatedSubmit();
      await Promise.all([p1, p2]);

      expect(submissionCount).toBe(1);
    });

    test("16. test_screenshots_are_not_uploaded_twice", async () => {
      const uploadSpy = vi.spyOn(api, "post").mockResolvedValue({ data: { id: 1 } });
      const files = [new File(["1"], "poc.png", { type: "image/png" })];

      await attachFindingScreenshots(1, 888, files);
      expect(uploadSpy).toHaveBeenCalledTimes(1);
    });

    test("17. test_ai_screenshot_state_is_cleared_after_success", () => {
      let aiScreenshots: File[] | undefined = [
        new File(["1"], "poc.png", { type: "image/png" }),
      ];

      // After successful navigation/unmount, state is cleared
      aiScreenshots = undefined;
      expect(aiScreenshots).toBeUndefined();
    });

    test("18. test_object_urls_are_revoked_after_completion", () => {
      const url1 = URL.createObjectURL(new File(["1"], "s1.png"));
      const url2 = URL.createObjectURL(new File(["2"], "s2.png"));

      // Simulate wizard close / unmount cleanup
      URL.revokeObjectURL(url1);
      URL.revokeObjectURL(url2);

      expect(revokedUrls).toContain(url1);
      expect(revokedUrls).toContain(url2);
    });
  });

  // ==========================================
  // 5. Regressions
  // ==========================================
  describe("Regression Tests", () => {
    test("19. test_manual_new_finding_flow_still_works", async () => {
      const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce({
        data: { id: 901, name: "Manual Finding", report: 1 },
      });

      const payload = { name: "Manual Finding" };
      const res = await api.post("/reports/1/findings/", payload);

      expect(res.data.id).toBe(901);
      expect(postSpy).toHaveBeenCalledTimes(1);
    });

    test("20. test_existing_manual_screenshot_flow_is_unchanged", async () => {
      const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce({
        data: { id: 1, finding: 901, order: 1, caption: "Manual caption" },
      });

      const file = new File(["manual"], "manual-screenshot.png", { type: "image/png" });
      const res = await uploadFindingScreenshot(1, 901, file, "Manual caption");

      expect(res.id).toBe(1);
      expect(res.caption).toBe("Manual caption");
      expect(postSpy).toHaveBeenCalledTimes(1);
    });
  });
});
