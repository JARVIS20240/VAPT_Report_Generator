/**
 * CVSS v3.1 scoring + vector parser, ported from the FIRST.org spec.
 *
 * Spec: https://www.first.org/cvss/v3.1/specification-document
 *
 * The server (`apps/cvss/services.py`, backed by the `cvss` PyPI lib) is the
 * source of truth on save. This module exists so the calculator can show a
 * live score as the analyst clicks radios — typing a vector into the calc
 * and pressing Save *must* result in the same number the server computes.
 * Any future CVSS spec patch needs to update both sides.
 */

// ---------------------------------------------------------------------------
// Metric tables — values straight from the FIRST.org v3.1 specification.
// ---------------------------------------------------------------------------

export const AV: Record<string, number> = { N: 0.85, A: 0.62, L: 0.55, P: 0.2 };
export const AC: Record<string, number> = { L: 0.77, H: 0.44 };
export const UI: Record<string, number> = { N: 0.85, R: 0.62 };
export const CIA: Record<string, number> = { N: 0, L: 0.22, H: 0.56 };

// PR depends on Scope. Two lookups, picked at scoring time.
export const PR_SCOPE_UNCHANGED: Record<string, number> = { N: 0.85, L: 0.62, H: 0.27 };
export const PR_SCOPE_CHANGED: Record<string, number> = { N: 0.85, L: 0.68, H: 0.5 };

// Temporal multipliers
export const E: Record<string, number> = { X: 1.0, U: 0.91, P: 0.94, F: 0.97, H: 1.0 };
export const RL: Record<string, number> = { X: 1.0, O: 0.95, T: 0.96, W: 0.97, U: 1.0 };
export const RC: Record<string, number> = { X: 1.0, U: 0.92, R: 0.96, C: 1.0 };

// CIA Requirements
export const CIAR: Record<string, number> = { X: 1.0, L: 0.5, M: 1.0, H: 1.5 };

// ---------------------------------------------------------------------------
// Metric metadata — drives the calculator UI without hard-coding labels there.
// ---------------------------------------------------------------------------

export type Severity = "info" | "low" | "medium" | "high" | "critical";

export interface MetricOption {
  value: string;
  label: string;
}

export interface MetricDef {
  key: string;
  label: string;
  short: string;
  group: "base" | "temporal" | "environmental";
  required: boolean;
  options: MetricOption[];
}

const ND: MetricOption = { value: "X", label: "Not Defined (X)" };

// Base — all required.
export const BASE_METRICS: MetricDef[] = [
  {
    key: "AV", label: "Attack Vector", short: "AV", group: "base", required: true,
    options: [
      { value: "N", label: "Network (N)" },
      { value: "A", label: "Adjacent (A)" },
      { value: "L", label: "Local (L)" },
      { value: "P", label: "Physical (P)" },
    ],
  },
  {
    key: "AC", label: "Attack Complexity", short: "AC", group: "base", required: true,
    options: [
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "PR", label: "Privileges Required", short: "PR", group: "base", required: true,
    options: [
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "UI", label: "User Interaction", short: "UI", group: "base", required: true,
    options: [
      { value: "N", label: "None (N)" },
      { value: "R", label: "Required (R)" },
    ],
  },
  {
    key: "S", label: "Scope", short: "S", group: "base", required: true,
    options: [
      { value: "U", label: "Unchanged (U)" },
      { value: "C", label: "Changed (C)" },
    ],
  },
  {
    key: "C", label: "Confidentiality", short: "C", group: "base", required: true,
    options: [
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "I", label: "Integrity", short: "I", group: "base", required: true,
    options: [
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "A", label: "Availability", short: "A", group: "base", required: true,
    options: [
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
];

export const TEMPORAL_METRICS: MetricDef[] = [
  {
    key: "E", label: "Exploit Code Maturity", short: "E", group: "temporal", required: false,
    options: [
      ND,
      { value: "U", label: "Unproven (U)" },
      { value: "P", label: "Proof-of-Concept (P)" },
      { value: "F", label: "Functional (F)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "RL", label: "Remediation Level", short: "RL", group: "temporal", required: false,
    options: [
      ND,
      { value: "O", label: "Official Fix (O)" },
      { value: "T", label: "Temporary Fix (T)" },
      { value: "W", label: "Workaround (W)" },
      { value: "U", label: "Unavailable (U)" },
    ],
  },
  {
    key: "RC", label: "Report Confidence", short: "RC", group: "temporal", required: false,
    options: [
      ND,
      { value: "U", label: "Unknown (U)" },
      { value: "R", label: "Reasonable (R)" },
      { value: "C", label: "Confirmed (C)" },
    ],
  },
];

export const ENVIRONMENTAL_METRICS: MetricDef[] = [
  {
    key: "CR", label: "Confidentiality Requirement", short: "CR", group: "environmental", required: false,
    options: [
      ND,
      { value: "L", label: "Low (L)" },
      { value: "M", label: "Medium (M)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "IR", label: "Integrity Requirement", short: "IR", group: "environmental", required: false,
    options: [
      ND,
      { value: "L", label: "Low (L)" },
      { value: "M", label: "Medium (M)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "AR", label: "Availability Requirement", short: "AR", group: "environmental", required: false,
    options: [
      ND,
      { value: "L", label: "Low (L)" },
      { value: "M", label: "Medium (M)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "MAV", label: "Modified Attack Vector", short: "MAV", group: "environmental", required: false,
    options: [
      ND,
      { value: "N", label: "Network (N)" },
      { value: "A", label: "Adjacent (A)" },
      { value: "L", label: "Local (L)" },
      { value: "P", label: "Physical (P)" },
    ],
  },
  {
    key: "MAC", label: "Modified Attack Complexity", short: "MAC", group: "environmental", required: false,
    options: [
      ND,
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "MPR", label: "Modified Privileges Required", short: "MPR", group: "environmental", required: false,
    options: [
      ND,
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "MUI", label: "Modified User Interaction", short: "MUI", group: "environmental", required: false,
    options: [
      ND,
      { value: "N", label: "None (N)" },
      { value: "R", label: "Required (R)" },
    ],
  },
  {
    key: "MS", label: "Modified Scope", short: "MS", group: "environmental", required: false,
    options: [
      ND,
      { value: "U", label: "Unchanged (U)" },
      { value: "C", label: "Changed (C)" },
    ],
  },
  {
    key: "MC", label: "Modified Confidentiality", short: "MC", group: "environmental", required: false,
    options: [
      ND,
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "MI", label: "Modified Integrity", short: "MI", group: "environmental", required: false,
    options: [
      ND,
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
  {
    key: "MA", label: "Modified Availability", short: "MA", group: "environmental", required: false,
    options: [
      ND,
      { value: "N", label: "None (N)" },
      { value: "L", label: "Low (L)" },
      { value: "H", label: "High (H)" },
    ],
  },
];

export const ALL_METRICS = [...BASE_METRICS, ...TEMPORAL_METRICS, ...ENVIRONMENTAL_METRICS];

export const VECTOR_PREFIX = "CVSS:3.1";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/**
 * The official CVSS roundup, which avoids FP error by working in integer space.
 * round(0.30000000000000004 → 0.3, not 0.4).
 *
 * From spec appendix A:
 *   int_input = round(value * 100000)
 *   if int_input % 10000 == 0: return int_input / 100000
 *   else:                      return (floor(int_input / 10000) + 1) / 10
 */
export function roundup(value: number): number {
  const intInput = Math.round(value * 100_000);
  if (intInput % 10_000 === 0) {
    return intInput / 100_000;
  }
  return (Math.floor(intInput / 10_000) + 1) / 10;
}

/** Phase 3 derive_severity: numeric base score → bucket. */
export function severityBucket(score: number): Severity {
  if (score === 0) return "info";
  if (score < 4.0) return "low";
  if (score < 7.0) return "medium";
  if (score < 9.0) return "high";
  return "critical";
}

// ---------------------------------------------------------------------------
// Parse / serialize vector string ↔ metric map
// ---------------------------------------------------------------------------

export type MetricMap = Record<string, string>;

const REQUIRED_BASE_KEYS = ["AV", "AC", "PR", "UI", "S", "C", "I", "A"];

const KEY_ORDER = [
  "AV", "AC", "PR", "UI", "S", "C", "I", "A",
  "E", "RL", "RC",
  "CR", "IR", "AR",
  "MAV", "MAC", "MPR", "MUI", "MS", "MC", "MI", "MA",
];

const ALLOWED: Record<string, string[]> = Object.fromEntries(
  ALL_METRICS.map((m) => [m.key, m.options.map((o) => o.value)]),
);

export class CvssVectorError extends Error {}

/**
 * Parse a CVSS v3.1 vector string into a metric map.
 *
 * Throws CvssVectorError on:
 * - missing / wrong prefix
 * - unknown metric key
 * - unknown metric value
 * - any required base metric absent
 *
 * Optional metrics absent from the input are simply absent from the result
 * (caller can treat that as "Not Defined" / "X").
 */
export function parseVector(vector: string): MetricMap {
  if (!vector) throw new CvssVectorError("vector is empty");
  const trimmed = vector.trim();
  const [prefix, ...rest] = trimmed.split("/");
  if (prefix !== VECTOR_PREFIX) {
    throw new CvssVectorError(`vector must start with "${VECTOR_PREFIX}/"`);
  }
  const out: MetricMap = {};
  for (const part of rest) {
    if (!part) continue;
    const [k, v] = part.split(":");
    if (!k || v === undefined) {
      throw new CvssVectorError(`malformed metric token "${part}"`);
    }
    if (!(k in ALLOWED)) {
      throw new CvssVectorError(`unknown metric "${k}"`);
    }
    if (!ALLOWED[k].includes(v)) {
      throw new CvssVectorError(`invalid value "${v}" for metric "${k}"`);
    }
    out[k] = v;
  }
  for (const required of REQUIRED_BASE_KEYS) {
    if (!(required in out)) {
      throw new CvssVectorError(`missing required base metric "${required}"`);
    }
  }
  return out;
}

/** Serialize a metric map back to canonical CVSS v3.1 vector form.
 *
 * - Required base metrics are emitted unconditionally (caller must supply).
 * - Optional metrics are emitted only if set to a non-"X" value.
 * - Order follows the FIRST.org canonical ordering.
 */
export function serializeVector(metrics: MetricMap): string {
  const parts = [VECTOR_PREFIX];
  for (const k of KEY_ORDER) {
    const v = metrics[k];
    if (v === undefined || v === null || v === "") continue;
    if (!REQUIRED_BASE_KEYS.includes(k) && v === "X") continue;
    parts.push(`${k}:${v}`);
  }
  return parts.join("/");
}

// ---------------------------------------------------------------------------
// Scoring — three independent functions for the three score types.
// ---------------------------------------------------------------------------

export interface ScoreResult {
  base: number;
  temporal: number;
  environmental: number;
  baseSeverity: Severity;
  temporalSeverity: Severity;
  environmentalSeverity: Severity;
}

function prValue(pr: string, scope: string): number {
  return scope === "C" ? PR_SCOPE_CHANGED[pr] : PR_SCOPE_UNCHANGED[pr];
}

/** Compute base score from a metric map. Returns 0 for incomplete maps. */
export function baseScore(m: MetricMap): number {
  const av = AV[m.AV];
  const ac = AC[m.AC];
  const pr = prValue(m.PR, m.S);
  const ui = UI[m.UI];
  const c = CIA[m.C];
  const i = CIA[m.I];
  const a = CIA[m.A];
  if ([av, ac, pr, ui].some((v) => v === undefined)) return 0;

  const iss = 1 - (1 - c) * (1 - i) * (1 - a);
  const impact = m.S === "C"
    ? 7.52 * (iss - 0.029) - 3.25 * Math.pow(iss - 0.02, 15)
    : 6.42 * iss;
  const exploitability = 8.22 * av * ac * pr * ui;

  if (impact <= 0) return 0;
  const raw = m.S === "C"
    ? Math.min(1.08 * (impact + exploitability), 10)
    : Math.min(impact + exploitability, 10);
  return roundup(raw);
}

/** Compute temporal score given a base score + temporal metrics.
 *  When all three temporals are X (or absent), returns the base score. */
export function temporalScore(base: number, m: MetricMap): number {
  const e = E[m.E ?? "X"] ?? 1.0;
  const rl = RL[m.RL ?? "X"] ?? 1.0;
  const rc = RC[m.RC ?? "X"] ?? 1.0;
  return roundup(base * e * rl * rc);
}

/** Compute environmental score from the full metric map. */
export function environmentalScore(m: MetricMap): number {
  // CIA requirements (X → 1.0)
  const cr = CIAR[m.CR ?? "X"] ?? 1.0;
  const ir = CIAR[m.IR ?? "X"] ?? 1.0;
  const ar = CIAR[m.AR ?? "X"] ?? 1.0;

  // Modified base metrics fall through to their base equivalents when X/absent.
  const mav = AV[m.MAV && m.MAV !== "X" ? m.MAV : m.AV];
  const mac = AC[m.MAC && m.MAC !== "X" ? m.MAC : m.AC];
  const mui = UI[m.MUI && m.MUI !== "X" ? m.MUI : m.UI];
  const ms = m.MS && m.MS !== "X" ? m.MS : m.S;
  const mprKey = m.MPR && m.MPR !== "X" ? m.MPR : m.PR;
  const mpr = prValue(mprKey, ms);

  const mc = CIA[m.MC && m.MC !== "X" ? m.MC : m.C];
  const mi = CIA[m.MI && m.MI !== "X" ? m.MI : m.I];
  const ma = CIA[m.MA && m.MA !== "X" ? m.MA : m.A];

  if ([mav, mac, mpr, mui, mc, mi, ma].some((v) => v === undefined)) return 0;

  const miss = Math.min(
    1 - (1 - mc * cr) * (1 - mi * ir) * (1 - ma * ar),
    0.915,
  );

  const modifiedImpact = ms === "C"
    ? 7.52 * (miss - 0.029) - 3.25 * Math.pow(miss * 0.9731 - 0.02, 13)
    : 6.42 * miss;

  if (modifiedImpact <= 0) return 0;

  const modifiedExploitability = 8.22 * mav * mac * mpr * mui;

  const innerCap = ms === "C"
    ? Math.min(1.08 * (modifiedImpact + modifiedExploitability), 10)
    : Math.min(modifiedImpact + modifiedExploitability, 10);

  const e = E[m.E ?? "X"] ?? 1.0;
  const rl = RL[m.RL ?? "X"] ?? 1.0;
  const rc = RC[m.RC ?? "X"] ?? 1.0;

  return roundup(roundup(innerCap) * e * rl * rc);
}

/** All three scores plus severity buckets. Convenience wrapper. */
export function scoreAll(m: MetricMap): ScoreResult {
  const base = baseScore(m);
  const temporal = temporalScore(base, m);
  const environmental = environmentalScore(m);
  return {
    base,
    temporal,
    environmental,
    baseSeverity: severityBucket(base),
    temporalSeverity: severityBucket(temporal),
    environmentalSeverity: severityBucket(environmental),
  };
}

/** Convenience: score a vector string end-to-end. Throws on bad vector. */
export function scoreVector(vector: string): ScoreResult & { vector: string; metrics: MetricMap } {
  const metrics = parseVector(vector);
  return {
    vector: serializeVector(metrics),
    metrics,
    ...scoreAll(metrics),
  };
}
