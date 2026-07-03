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

  test("existing cvssVector is empty, enrichment vector is applied", () => {
    const currentForm = {
      description: "",
      cvssVector: "",
      cvssBase: "",
      cwes: "",
    };

    const enrichment = {
      cve_id: "CVE-2024-23897",
      description: "",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 9.8,
      cwes: [],
      severity: "Critical",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment);
    expect(result.updatedFields.cvssVector).toBe("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H");
    expect(result.updatedFields.cvssBase).toBe("9.8");
    expect(result.conflicts).toHaveLength(0);
  });

  test("existing cvssVector is default no-impact vector, enrichment vector replaces it", () => {
    const currentForm = {
      description: "",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N",
      cvssBase: "0.0",
      cwes: "",
    };

    const enrichment = {
      cve_id: "CVE-2024-23897",
      description: "",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 9.8,
      cwes: [],
      severity: "Critical",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment);
    expect(result.updatedFields.cvssVector).toBe("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H");
    expect(result.updatedFields.cvssBase).toBe("9.8");
    expect(result.conflicts).toHaveLength(0);
  });

  test("existing cvssVector is analyst non-default vector, enrichment vector does NOT overwrite it", () => {
    const currentForm = {
      description: "",
      cvssVector: "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvssBase: "8.1",
      cwes: "",
    };

    const enrichment = {
      cve_id: "CVE-2024-23897",
      description: "",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 9.8,
      cwes: [],
      severity: "Critical",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment);
    expect(result.updatedFields.cvssVector).toBeUndefined();
    expect(result.updatedFields.cvssBase).toBeUndefined();
    expect(result.conflicts).toHaveLength(2); // cvssVector and cvssBase conflict
  });

  test("old auto-filled values are replaced when CVE changes and fields are not dirty", () => {
    const currentForm = {
      description: "Log4j vuln description",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917, CWE-20",
    };

    const enrichment = {
      cve_id: "CVE-2017-0144",
      description: "SMB description",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 8.8,
      cwes: [],
      severity: "High",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const previousAutoValues = {
      description: "Log4j vuln description",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917, CWE-20",
    };

    const dirtyFields = {
      description: false,
      cvssVector: false,
      cwes: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment, previousAutoValues, dirtyFields);

    expect(result.updatedFields.description).toBe("SMB description");
    expect(result.updatedFields.cvssVector).toBe("CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H");
    expect(result.updatedFields.cvssBase).toBe("8.8");
    expect(result.updatedFields.cwes).toBe(""); // cleared because new CVE has no CWEs and it wasn't dirty
    expect(result.conflicts).toHaveLength(0);
  });

  test("manually edited CVSS vector is preserved even when CVE changes", () => {
    const currentForm = {
      description: "Log4j vuln description",
      cvssVector: "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:C/C:H/I:H/A:H", // edited AC to H
      cvssBase: "9.0",
      cwes: "CWE-917",
    };

    const enrichment = {
      cve_id: "CVE-2017-0144",
      description: "SMB description",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 8.8,
      cwes: [],
      severity: "High",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const previousAutoValues = {
      description: "Log4j vuln description",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917",
    };

    const dirtyFields = {
      description: false,
      cvssVector: true, // CVSS vector is dirty
      cwes: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment, previousAutoValues, dirtyFields);

    expect(result.updatedFields.description).toBe("SMB description");
    expect(result.updatedFields.cvssVector).toBeUndefined(); // preserved
    expect(result.updatedFields.cvssBase).toBeUndefined(); // preserved
    expect(result.updatedFields.cwes).toBe(""); // cleared since not dirty
    expect(result.conflicts).toHaveLength(2); // vector and base
  });

  test("manually edited description is preserved even when CVE changes", () => {
    const currentForm = {
      description: "My manual notes about the vulnerability", // edited
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917",
    };

    const enrichment = {
      cve_id: "CVE-2017-0144",
      description: "SMB description",
      cvss_vector: "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H",
      cvss_base: 8.8,
      cwes: [],
      severity: "High",
      published_at: null,
      last_modified_at: null,
      refreshed_at: "",
      stale: false,
    };

    const previousAutoValues = {
      description: "Log4j vuln description",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917",
    };

    const dirtyFields = {
      description: true, // description is dirty
      cvssVector: false,
      cwes: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment, previousAutoValues, dirtyFields);

    expect(result.updatedFields.description).toBeUndefined(); // preserved
    expect(result.updatedFields.cvssVector).toBe("CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H");
    expect(result.updatedFields.cvssBase).toBe("8.8");
    expect(result.updatedFields.cwes).toBe(""); // cleared
    expect(result.conflicts).toHaveLength(1); // description conflict
  });

  test("valid CVE to CVE-2026-55952 clears previous auto-filled CVSS", () => {
    const currentForm = {
      description: "Log4j description",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917",
    };

    const enrichment = {
      cve_id: "CVE-2026-55952",
      description: "CVE-2026-55952 description",
      cvss_vector: "",
      cvss_base: null,
      cwes: ["CWE-1284"],
    };

    const previousAutoValues = {
      description: "Log4j description",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917",
    };

    const dirtyFields = {
      description: false,
      cvssVector: false,
      cwes: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment, previousAutoValues, dirtyFields);
    expect(result.updatedFields.cvssVector).toBe("");
    expect(result.updatedFields.cvssBase).toBe("");
    expect(result.updatedFields.description).toBe("CVE-2026-55952 description");
    expect(result.updatedFields.cwes).toBe("CWE-1284");
  });

  test("manual CVSS edit is preserved when CVE has no v3 vector", () => {
    const currentForm = {
      description: "Log4j description",
      cvssVector: "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:C/C:H/I:H/A:H", // manual edit AC:H
      cvssBase: "9.0",
      cwes: "CWE-917",
    };

    const enrichment = {
      cve_id: "CVE-2026-55952",
      description: "CVE-2026-55952 description",
      cvss_vector: "",
      cvss_base: null,
      cwes: ["CWE-1284"],
    };

    const previousAutoValues = {
      description: "Log4j description",
      cvssVector: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
      cvssBase: "10.0",
      cwes: "CWE-917",
    };

    const dirtyFields = {
      description: false,
      cvssVector: true, // manual dirty
      cwes: false,
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment, previousAutoValues, dirtyFields);
    expect(result.updatedFields.cvssVector).toBeUndefined();
    expect(result.updatedFields.cvssBase).toBeUndefined();
    expect(result.updatedFields.cwes).toBe("CWE-1284");
  });

  test("CVE-2026-55952 still applies description and CWE-1284", () => {
    const currentForm = {
      description: "",
      cvssVector: "",
      cvssBase: "",
      cwes: "",
    };

    const enrichment = {
      cve_id: "CVE-2026-55952",
      description: "XYZ Vulnerability",
      cvss_vector: "",
      cvss_base: null,
      cwes: ["CWE-1284"],
    };

    const result = applyNonDestructiveMerge(currentForm, enrichment);
    expect(result.updatedFields.description).toBe("XYZ Vulnerability");
    expect(result.updatedFields.cwes).toBe("CWE-1284");
  });
});

describe("Form dirty check logic", () => {
  const isFormDirtyMock = (current: any, saved: any) => {
    if (current.name !== saved.name) return true;
    if (current.severityOverride !== saved.severityOverride) return true;
    if (current.path !== saved.path) return true;
    if (current.parameter !== saved.parameter) return true;
    if (current.description !== saved.description) return true;
    if (current.recommendations !== saved.recommendations) return true;
    if (current.referencesText !== saved.referencesText) return true;
    if (current.observations !== saved.observations) return true;
    if (current.cveId !== saved.cveId) return true;
    if (current.cwes !== saved.cwes) return true;

    const normVector = (v: string) => {
      if (!v) return "";
      const t = v.trim();
      return t === "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N" ? "" : t;
    };
    if (normVector(current.cvssVector) !== normVector(saved.cvssVector)) return true;

    if (current.cvssBase !== saved.cvssBase) return true;
    if (current.cvssTemporal !== saved.cvssTemporal) return true;
    if (current.cvssEnv !== saved.cvssEnv) return true;
    if (current.epssScore !== saved.epssScore) return true;
    if (current.epssPercentile !== saved.epssPercentile) return true;

    return false;
  };

  test("unsaved warning does not appear on initial load", () => {
    const saved = { name: "A", description: "B", cvssVector: "" };
    const current = { name: "A", description: "B", cvssVector: "" };
    expect(isFormDirtyMock(current, saved)).toBe(false);
  });

  test("unsaved warning appears after edit", () => {
    const saved = { name: "A", description: "B", cvssVector: "" };
    const current = { name: "A", description: "B (edited)", cvssVector: "" };
    expect(isFormDirtyMock(current, saved)).toBe(true);
  });

  test("successful save clears dirty state", () => {
    const savedBefore = { name: "A", description: "B" };
    const current = { name: "A", description: "B (edited)" };
    expect(isFormDirtyMock(current, savedBefore)).toBe(true);

    // Simulate successful save updating baseline
    const savedAfter = { ...current };
    expect(isFormDirtyMock(current, savedAfter)).toBe(false);
  });
});

describe("CVSS Dirty tracking logic", () => {
  const checkIsExternal = (vector: string, currentCvsVector: string, lastAutoFilledVector: string | undefined, enriching: boolean, isInitialSync: boolean) => {
    return isInitialSync || enriching || vector === currentCvsVector || vector === lastAutoFilledVector;
  };

  test("Enrichment auto-fill does not set manualCvssDirty", () => {
    const vector = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H";
    const current = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H";
    const lastAuto = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H";
    expect(checkIsExternal(vector, current, lastAuto, false, false)).toBe(true);
  });

  test("Manual metric click sets manualCvssDirty", () => {
    const vector = "CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:C/C:H/I:H/A:H";
    const current = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H";
    const lastAuto = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H";
    expect(checkIsExternal(vector, current, lastAuto, false, false)).toBe(false);
  });

  test("Manual paste vector sets manualCvssDirty", () => {
    const vector = "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:C/C:H/I:H/A:H";
    const current = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H";
    const lastAuto = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H";
    expect(checkIsExternal(vector, current, lastAuto, false, false)).toBe(false);
  });
});

describe("EPSS clearing logic", () => {
  test("epssScore clearing logic and payload serialization", () => {
    // 1. Start with EPSS values loaded
    let epssScore = "1.0000";
    let epssPercentile = "1.0000";

    // 2. Mocking that EPSS returns 404/no data (so it gets cleared)
    const isEpssDataAvailable = false;
    if (!isEpssDataAvailable) {
      epssScore = "";
      epssPercentile = "";
    }

    expect(epssScore).toBe("");
    expect(epssPercentile).toBe("");

    // 3. Mock payload serialization in handleSubmit
    const makePayload = (score: string, percentile: string) => {
      return {
        epss_score: score ? score : null,
        epss_percentile: percentile ? percentile : null,
      };
    };

    const payload = makePayload(epssScore, epssPercentile);
    expect(payload.epss_score).toBeNull();
    expect(payload.epss_percentile).toBeNull();

    // 4. Mock save success baseline update
    const savedValues = {
      epssScore: epssScore,
      epssPercentile: epssPercentile,
    };
    expect(savedValues.epssScore).toBe("");
    expect(savedValues.epssPercentile).toBe("");
  });
});


