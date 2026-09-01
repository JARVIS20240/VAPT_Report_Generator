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

// ---------------------------------------------------------------------------
// Phase 8 Dashboard Types
// ---------------------------------------------------------------------------

export interface SeverityDistribution {
  critical: number;
  high: number;
  medium: number;
  low: number;
  info: number;
}

export interface MyProjectSummary {
  id: number;
  name: string;
  client_name: string;
}

export interface MyOpenReportSummary {
  id: number;
  title: string;
  report_code: string;
  status: string;
  project_name: string;
  test_end: string | null;
}

export interface RecentActivityItem {
  action: string;
  object_type: string;
  object_repr: string;
  ts: string;
  actor_name: string;
}

export interface DashboardMeData {
  my_projects: MyProjectSummary[];
  my_open_reports: MyOpenReportSummary[];
  severity_distribution: SeverityDistribution;
  recent_activity: RecentActivityItem[];
}

export interface AnalystWorkloadItem {
  analyst_id: number;
  analyst_name: string;
  open_reports: number;
  final_reports: number;
  total_reports: number;
}

export interface OverdueReportItem {
  id: number;
  title: string;
  report_code: string;
  project_name: string;
  test_end: string;
  days_overdue: number;
}

export interface ToolWideStats {
  total_clients: number;
  total_projects: number;
  total_reports: number;
  total_findings: number;
  severity_distribution: SeverityDistribution;
}

export interface DashboardTeamData {
  scope: "lead" | "admin";
  team_workload: AnalystWorkloadItem[];
  overdue_reports: OverdueReportItem[];
  tool_wide_stats?: ToolWideStats;
}

export interface AuditLogEntry {
  id: number;
  actor_id: number | null;
  actor_name: string;
  action: "create" | "update" | "delete" | string;
  object_type: string;
  object_id: string;
  object_repr: string;
  before: Record<string, any> | null;
  after: Record<string, any> | null;
  ts: string;
}

export interface PaginatedAuditLogResponse {
  count: number;
  next: string | null;
  previous: string | null;
  results: AuditLogEntry[];
}

// ---------------------------------------------------------------------------
// Phase 9 AI Assist Types
// ---------------------------------------------------------------------------

export interface AICallRecord {
  id: number;
  actor: number;
  actor_email: string;
  actor_name: string;
  feature: "recommendations" | "polish_description" | "executive_summary" | string;
  provider: string;
  model: string;
  prompt_version: string;
  finding: number | null;
  finding_serial: number | null;
  report: number | null;
  report_code: string | null;
  input_hash: string;
  input_redacted: string;
  output: string;
  accepted: boolean | null;
  succeeded: boolean;
  error_message: string | null;
  tokens_in: number | null;
  tokens_out: number | null;
  latency_ms: number | null;
  ts: string;
}

export interface PaginatedAICallResponse {
  count: number;
  next: string | null;
  previous: string | null;
  results: AICallRecord[];
}



