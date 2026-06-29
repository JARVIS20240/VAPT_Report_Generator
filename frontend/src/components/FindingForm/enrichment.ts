import { api } from "@/lib/api";

export interface CveEnrichmentData {
  cve_id: string;
  description: string;
  cvss_vector: string;
  cvss_base: number | null;
  severity: string;
  cwes: string[];
  published_at: string | null;
  last_modified_at: string | null;
  refreshed_at: string;
  stale: boolean;
}

export interface EpssEnrichmentData {
  cve_id: string;
  score: number;
  percentile: number;
  refreshed_at: string;
  stale: boolean;
}

export interface CweCatalogData {
  cwe_id: string;
  name: string;
  description: string;
  weakness_abstraction: string;
}

export async function fetchCveEnrichment(cveId: string): Promise<CveEnrichmentData> {
  const { data } = await api.get<CveEnrichmentData>(`/enrich/cve/${encodeURIComponent(cveId)}`);
  return data;
}

export async function fetchEpssEnrichment(cveId: string): Promise<EpssEnrichmentData> {
  const { data } = await api.get<EpssEnrichmentData>(`/enrich/epss/${encodeURIComponent(cveId)}`);
  return data;
}

export async function fetchCwe(cweId: string): Promise<CweCatalogData> {
  const { data } = await api.get<CweCatalogData>(`/enrich/cwe/${encodeURIComponent(cweId)}`);
  return data;
}

export interface FormFields {
  description: string;
  cvssVector: string;
  cvssBase: string;
  cwes: string;
}

export interface MergeResult {
  updatedFields: Partial<FormFields>;
  conflicts: { field: keyof FormFields; currentValue: string; enrichedValue: string }[];
}

export function applyNonDestructiveMerge(
  currentForm: FormFields,
  enrichment: Partial<CveEnrichmentData>
): MergeResult {
  const updatedFields: Partial<FormFields> = {};
  const conflicts: { field: keyof FormFields; currentValue: string; enrichedValue: string }[] = [];

  // Description
  if (enrichment.description) {
    if (!currentForm.description.trim()) {
      updatedFields.description = enrichment.description;
    } else if (currentForm.description.trim() !== enrichment.description.trim()) {
      conflicts.push({
        field: "description",
        currentValue: currentForm.description,
        enrichedValue: enrichment.description,
      });
    }
  }

  // CVSS Vector
  if (enrichment.cvss_vector) {
    if (!currentForm.cvssVector.trim()) {
      updatedFields.cvssVector = enrichment.cvss_vector;
    } else if (currentForm.cvssVector.trim() !== enrichment.cvss_vector.trim()) {
      conflicts.push({
        field: "cvssVector",
        currentValue: currentForm.cvssVector,
        enrichedValue: enrichment.cvss_vector,
      });
    }
  }

  // CVSS Base
  if (enrichment.cvss_base !== undefined && enrichment.cvss_base !== null) {
    const enrichedBase = String(enrichment.cvss_base);
    if (!currentForm.cvssBase.trim()) {
      updatedFields.cvssBase = enrichedBase;
    } else if (currentForm.cvssBase.trim() !== enrichedBase) {
      conflicts.push({
        field: "cvssBase",
        currentValue: currentForm.cvssBase,
        enrichedValue: enrichedBase,
      });
    }
  }

  // CWE IDs
  if (enrichment.cwes && enrichment.cwes.length > 0) {
    const enrichedCwes = enrichment.cwes.join(", ");
    if (!currentForm.cwes.trim()) {
      updatedFields.cwes = enrichedCwes;
    } else {
      const currentCweList = currentForm.cwes
        .split(",")
        .map((s) => s.trim().toUpperCase())
        .filter(Boolean)
        .sort();
      const enrichedCweList = [...enrichment.cwes].map((s) => s.trim().toUpperCase()).sort();

      if (JSON.stringify(currentCweList) !== JSON.stringify(enrichedCweList)) {
        conflicts.push({
          field: "cwes",
          currentValue: currentForm.cwes,
          enrichedValue: enrichedCwes,
        });
      }
    }
  }

  return { updatedFields, conflicts };
}
