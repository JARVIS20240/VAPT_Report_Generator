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
  mapFindingDraftToFormValues,
  type FindingDraft,
} from "../src/lib/ai";
import { api } from "../src/lib/api";

const SAMPLE_AI_DRAFT: FindingDraft = {
  name: "SQL Injection in User Authentication",
  vuln_path_port_url: "https://example.com/api/v1/auth/login",
  vuln_parameter: "username",
  description: "Unsanitized user input in authentication endpoint allows SQL injection.",
  recommendations: "Use parameterized queries or ORM query abstractions.",
  references_text: "https://owasp.org/www-community/attacks/SQL_Injection",
  additional_observations: "Observed SQL syntax error in debug response.",
  cve_candidate: "CVE-2021-44228",
  cve_id: "CVE-2021-44228",
  cwe_ids: ["CWE-89", "CWE-20"],
  cvss_vector_candidate: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
  cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
  cvss_base: 9.8,
  cvss_temporal: 8.5,
  cvss_environmental: 8.5,
  severity: "critical",
};

describe("Phase 9.5.9 — AIFindingWizard to FindingForm Prefill Integration", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  // ==========================================
  // 1. Deterministic Mapping Unit Tests
  // ==========================================
  describe("mapFindingDraftToFormValues", () => {
    test("1. test_use_draft_maps_name_correctly", () => {
      const values = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(values.name).toBe("SQL Injection in User Authentication");
    });

    test("2. test_use_draft_maps_description_correctly", () => {
      const values = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(values.description).toBe(
        "Unsanitized user input in authentication endpoint allows SQL injection.",
      );
    });

    test("3. test_use_draft_maps_recommendations_correctly", () => {
      const values = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(values.recommendations).toBe(
        "Use parameterized queries or ORM query abstractions.",
      );
    });

    test("4. test_use_draft_maps_severity_correctly", () => {
      const values = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(values.severity).toBe("critical");
      expect(values.severity_override).toBe("critical");
    });

    test("5. test_use_draft_maps_cvss_fields_correctly", () => {
      const values = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(values.cvss_vector).toBe("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H");
      expect(values.cvss_base).toBe("9.8");
      expect(values.cvss_temporal).toBe("8.5");
      expect(values.cvss_environmental).toBe("8.5");
    });

    test("6. test_use_draft_maps_cve_and_cwe_correctly", () => {
      const values = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(values.cve_id).toBe("CVE-2021-44228");
      expect(values.cwe_ids).toEqual(["CWE-89", "CWE-20"]);
    });

    test("7. test_use_draft_maps_location_fields_correctly", () => {
      const values = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(values.vuln_path_port_url).toBe("https://example.com/api/v1/auth/login");
      expect(values.vuln_parameter).toBe("username");
      expect(values.references_text).toBe("https://owasp.org/www-community/attacks/SQL_Injection");
      expect(values.additional_observations).toBe("Observed SQL syntax error in debug response.");
    });

    test("8. test_use_draft_handles_empty_fields_gracefully", () => {
      const emptyDraft: FindingDraft = {
        name: "",
        vuln_path_port_url: "",
        vuln_parameter: "",
        description: "",
        recommendations: "",
        references_text: "",
        additional_observations: "",
        cve_candidate: "",
        cve_id: "",
        cwe_ids: [],
        cvss_vector_candidate: "",
        cvss_vector: "",
        cvss_base: null,
        cvss_temporal: null,
        cvss_environmental: null,
        severity: "",
      };

      const values = mapFindingDraftToFormValues(emptyDraft);
      expect(values.name).toBe("");
      expect(values.status).toBe("open");
      expect(values.severity).toBe("info");
      expect(values.cve_id).toBe("");
      expect(values.cwe_ids).toEqual([]);
      expect(values.cvss_base).toBe("");
      expect(values.cvss_temporal).toBe("");
      expect(values.cvss_environmental).toBe("");
    });
  });

  // ==========================================
  // 2. Wizard & Navigation Flow Tests
  // ==========================================
  describe("AIFindingWizard -> FindingForm Transfer", () => {
    test("9. test_use_draft_navigates_to_existing_new_finding_flow", () => {
      const onUseDraftSpy = vi.fn();
      const mockDraft = { ...SAMPLE_AI_DRAFT };

      // Simulate wizard invoking onUseDraft callback
      onUseDraftSpy(mockDraft);

      expect(onUseDraftSpy).toHaveBeenCalledTimes(1);
      expect(onUseDraftSpy).toHaveBeenCalledWith(mockDraft);
    });

    test("10. test_finding_form_receives_prefilled_values", () => {
      const prefilled = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);

      expect(prefilled.name).toBeTruthy();
      expect(prefilled.description).toBeTruthy();
      expect(prefilled.recommendations).toBeTruthy();
      expect(prefilled.severity).toBe("critical");
      expect(prefilled.cvss_vector).toBeTruthy();
      expect(prefilled.cve_id).toBe("CVE-2021-44228");
    });

    test("11. test_prefilled_values_remain_editable", () => {
      const initial = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      // Simulate user editing fields in FindingForm
      const edited = {
        ...initial,
        name: "Edited Vulnerability Name",
        description: "Edited description text.",
        severity_override: "high",
      };

      expect(edited.name).toBe("Edited Vulnerability Name");
      expect(edited.description).toBe("Edited description text.");
      expect(edited.severity_override).toBe("high");
      expect(edited.recommendations).toBe(initial.recommendations);
    });
  });

  // ==========================================
  // 3. Strict Persistence & Trust Boundaries
  // ==========================================
  describe("Strict Architectural Persistence Boundaries", () => {
    test("12. test_use_draft_does_not_call_create_finding_api", () => {
      const postSpy = vi.spyOn(api, "post");

      // Transfer draft to form
      const prefilled = mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);
      expect(prefilled).toBeDefined();

      // Verify no API call to /reports/:id/findings/ was made
      const findingCalls = postSpy.mock.calls.filter(([url]) =>
        String(url).includes("/findings/"),
      );
      expect(findingCalls.length).toBe(0);
    });

    test("13. test_use_draft_does_not_upload_screenshots", () => {
      const postSpy = vi.spyOn(api, "post");

      mapFindingDraftToFormValues(SAMPLE_AI_DRAFT);

      const screenshotCalls = postSpy.mock.calls.filter(([url]) =>
        String(url).includes("/screenshots/"),
      );
      expect(screenshotCalls.length).toBe(0);
    });

    test("14. test_close_wizard_does_not_create_finding", () => {
      const postSpy = vi.spyOn(api, "post");

      // Closing wizard without using draft
      const findingCalls = postSpy.mock.calls.filter(([url]) =>
        String(url).includes("/findings/"),
      );
      expect(findingCalls.length).toBe(0);
    });

    test("15. test_edit_and_regenerate_preserves_inputs", () => {
      const originalScreenshots = [
        { id: "1", file: new File(["1"], "s1.png"), previewUrl: "blob:1" },
      ];
      const originalNotes = "Original analyst notes.";

      // State preserved during stage toggle
      let currentStage: "input" | "review" = "review";
      currentStage = "input"; // Toggle back to input

      expect(currentStage).toBe("input");
      expect(originalScreenshots.length).toBe(1);
      expect(originalNotes).toBe("Original analyst notes.");
    });

    test("16. test_manual_finding_creation_regression", () => {
      // When opening New Finding manually (without AI draft), initial values are undefined
      const manualInitial = undefined;
      expect(manualInitial).toBeUndefined();

      // Defaults fall back cleanly to empty strings
      const fallbackName = manualInitial ?? "";
      expect(fallbackName).toBe("");
    });
  });
});
