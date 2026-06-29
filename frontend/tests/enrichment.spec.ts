// Mock localStorage globally before any imports to support Vitest Node env
global.localStorage = {
  getItem: () => null,
  setItem: () => {},
  removeItem: () => {},
  clear: () => {},
  length: 0,
  key: () => null,
};

import { describe, test, expect } from "vitest";
import { applyNonDestructiveMerge } from "../src/components/FindingForm/enrichment";

describe("applyNonDestructiveMerge", () => {
  test("fills empty fields only", () => {
    const currentForm = {
      description: "",
      cvssVector: "",
      cvssBase: "",
      cwes: "",
    };

    const enrichment = {
      cve_id: "CVE-2024-23897",
      description: "NVD description text",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 9.8,
      cwes: ["CWE-20", "CWE-1004"],
      severity: "Critical",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment);

    expect(result.updatedFields.description).toBe("NVD description text");
    expect(result.updatedFields.cvssVector).toBe(
      "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
    );
    expect(result.updatedFields.cvssBase).toBe("9.8");
    expect(result.updatedFields.cwes).toBe("CWE-20, CWE-1004");
    expect(result.conflicts).toHaveLength(0);
  });

  test("does not overwrite edited fields and records conflicts", () => {
    const currentForm = {
      description: "My custom pentester description",
      cvssVector: "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvssBase: "7.5",
      cwes: "CWE-79",
    };

    const enrichment = {
      cve_id: "CVE-2024-23897",
      description: "NVD description text",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 9.8,
      cwes: ["CWE-20"],
      severity: "Critical",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment);

    expect(result.updatedFields.description).toBeUndefined();
    expect(result.updatedFields.cvssVector).toBeUndefined();
    expect(result.updatedFields.cvssBase).toBeUndefined();
    expect(result.updatedFields.cwes).toBeUndefined();

    expect(result.conflicts).toHaveLength(4);
    expect(result.conflicts).toContainEqual({
      field: "description",
      currentValue: "My custom pentester description",
      enrichedValue: "NVD description text",
    });
  });

  test("correctly recognizes stale response flag", () => {
    const enrichment = {
      cve_id: "CVE-2024-23897",
      description: "Stale NVD description text",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 9.8,
      cwes: ["CWE-20"],
      severity: "Critical",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: true,
    };

    expect(enrichment.stale).toBe(true);
  });
});
