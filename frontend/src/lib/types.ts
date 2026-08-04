/** Shared API types for Phase 2 domain models. */
import type { Role } from "./auth";

export interface ClientRecord {
  id: number;
  name: string;
  code: string;
  contact_email: string;
  logo: string | null;
  project_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectMember {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: Role;
}

export interface ProjectRecord {
  id: number;
  client: number;
  client_name: string;
  name: string;
  scope: string;
  start_date: string | null;
  end_date: string | null;
  lead: ProjectMember | null;
  members: ProjectMember[];
  created_at: string;
  updated_at: string;
}

export type ReportStatus = "draft" | "preview" | "final";
export type ReportType = "certin_olpst" | "generic";

export interface ReportRecord {
  id: number;
  project: number;
  project_name: string;
  client_id: number;
  client_name: string;
  title: string;
  report_code: string;
  type: ReportType;
  status: ReportStatus;
  is_locked: boolean;
  submitter: number;
  submitter_email: string;
  submitted_on: string | null;
  test_start: string | null;
  test_end: string | null;
  testbed_description: string;
  contact_person: string;
  template: number | null;
  created_at: string;
  updated_at: string;
}

export type Severity = "info" | "low" | "medium" | "high" | "critical";

export type FindingStatus = "open" | "confirmed" | "remediated" | "risk_accepted" | "false_positive";

export interface FindingScreenshotRecord {
  id: number;
  finding: number;
  image: string | null;
  image_url: string | null;
  caption: string;
  order: number;
  created_at: string;
  updated_at: string;
}

export interface FindingRecord {
  id: number;
  report: number;
  serial_no: number;
  name: string;
  status: FindingStatus;
  severity: Severity;
  severity_override: Severity | "";
  severity_derived: Severity;
  vuln_path_port_url: string;
  vuln_parameter: string;
  description: string;
  recommendations: string;
  references_text: string;
  additional_observations: string;
  cve_id: string;
  cwe_ids: string[];
  cvss_vector: string;
  cvss_base: string | null;
  cvss_temporal: string | null;
  cvss_environmental: string | null;
  epss_score: string | null;
  epss_percentile: string | null;
  epss_fetched_at: string | null;
  nvd_fetched_at: string | null;
  screenshots: FindingScreenshotRecord[];
  created_at: string;
  updated_at: string;
}

export interface FindingWritePayload {
  name: string;
  status?: FindingStatus;
  severity_override?: Severity | "";
  vuln_path_port_url?: string;
  vuln_parameter?: string;
  description?: string;
  recommendations?: string;
  references_text?: string;
  additional_observations?: string;
  cve_id?: string;
  cwe_ids?: string[];
  cvss_vector?: string;
  cvss_base?: string | null;
  cvss_temporal?: string | null;
  cvss_environmental?: string | null;
  epss_score?: string | null;
  epss_percentile?: string | null;
}

export interface SharedReportContextRecord {
  vulnerable_location: string;
  key_observations: string;
  draft_key_observations: string | null;
  manpower: Array<{ name: string; role: string }>;
  standards: Array<{ standard: string; version: string; applicability: string }>;
  tools: Array<{ tool: string; version: string; purpose: string }>;
}
