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

export function isUnsetCvssVector(vector: string | null | undefined): boolean {
  if (!vector) return true;
  const trimmed = vector.trim();
  return (
    trimmed === "" ||
    trimmed === "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N"
  );
}

export function isUnsetCvssBase(base: string | null | undefined): boolean {
  if (!base) return true;
  const trimmed = base.trim();
  return trimmed === "" || trimmed === "0" || trimmed === "0.0";
}

export function shouldApplyEnrichedField(
  currentValue: string,
  _incomingValue: string,
  previousAutoValue: string | undefined,
  isDefault: boolean,
  isDirty: boolean
): boolean {
  if (isDefault) return true;
  if (previousAutoValue !== undefined && currentValue.trim() === previousAutoValue.trim()) {
    return true;
  }
  if (!isDirty) return true;
  return false;
}

export interface DirtyFields {
  description?: boolean;
  cvssVector?: boolean;
  cwes?: boolean;
}

export function applyNonDestructiveMerge(
  currentForm: FormFields,
  enrichment: Partial<CveEnrichmentData>,
  previousAutoValues?: Partial<FormFields>,
  dirtyFields?: DirtyFields
): MergeResult {
  const updatedFields: Partial<FormFields> = {};
  const conflicts: { field: keyof FormFields; currentValue: string; enrichedValue: string }[] = [];

  // Description
  if (enrichment.description !== undefined) {
    const enrichedDesc = enrichment.description;
    const isDescDefault = !currentForm.description.trim();
    const isDescDirty = dirtyFields?.description ?? true;
    const prevDesc = previousAutoValues?.description;

    if (shouldApplyEnrichedField(currentForm.description, enrichedDesc, prevDesc, isDescDefault, isDescDirty)) {
      updatedFields.description = enrichedDesc;
    } else if (currentForm.description.trim() !== enrichedDesc.trim()) {
      conflicts.push({
        field: "description",
        currentValue: currentForm.description,
        enrichedValue: enrichedDesc,
      });
    }
  }

  // CVSS Vector
  if (enrichment.cvss_vector !== undefined) {
    const enrichedVector = enrichment.cvss_vector;
    const isVectorDefault = isUnsetCvssVector(currentForm.cvssVector);
    const isVectorDirty = dirtyFields?.cvssVector ?? true;
    const prevVector = previousAutoValues?.cvssVector;

    if (shouldApplyEnrichedField(currentForm.cvssVector, enrichedVector, prevVector, isVectorDefault, isVectorDirty)) {
      updatedFields.cvssVector = enrichedVector;
    } else if (currentForm.cvssVector.trim() !== enrichedVector.trim()) {
      // If the enriched vector is the default one, or matches the current one, it's not a conflict.
      if (enrichedVector.trim() !== "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N") {
        conflicts.push({
          field: "cvssVector",
          currentValue: currentForm.cvssVector,
          enrichedValue: enrichedVector,
        });
      }
    }
  }

  // CVSS Base
  if (enrichment.cvss_base !== undefined) {
    const enrichedBase = enrichment.cvss_base !== null ? String(enrichment.cvss_base) : "";
    const isBaseDefault = isUnsetCvssBase(currentForm.cvssBase);
    const isBaseDirty = dirtyFields?.cvssVector ?? true; // CVSS Base relies on CVSS Vector
    const prevBase = previousAutoValues?.cvssBase;

    if (shouldApplyEnrichedField(currentForm.cvssBase, enrichedBase, prevBase, isBaseDefault, isBaseDirty)) {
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
  if (enrichment.cwes !== undefined) {
    const enrichedCwes = enrichment.cwes.length > 0 ? enrichment.cwes.join(", ") : "";
    const isCwesDefault = !currentForm.cwes.trim();
    const isCwesDirty = dirtyFields?.cwes ?? true;
    const prevCwes = previousAutoValues?.cwes;

    if (shouldApplyEnrichedField(currentForm.cwes, enrichedCwes, prevCwes, isCwesDefault, isCwesDirty)) {
      updatedFields.cwes = enrichedCwes;
    } else {
      if (enrichedCwes) {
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
  }

  return { updatedFields, conflicts };
}

