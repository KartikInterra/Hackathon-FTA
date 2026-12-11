export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH';

export type IncidentStatus =
  | 'RESOLVED'
  | 'AWAITING_ASSIGNMENT'
  | 'AWAITING_APPROVAL'
  | 'REJECTED';

export type UserRole = 'MANAGER' | 'EMPLOYEE';

export type ScenarioType =
  | 'CACHE_OVERFLOW'
  | 'SERVER_HANG'
  | 'PAYMENT_TIMEOUT'
  | 'DATABASE_TIMEOUT'
  | 'CHECKOUT_CODE_BUG';

export interface User {
  id: number;
  full_name: string;
  email: string;
  role: UserRole;
  specialty: string;
  created_at: string;
  assigned_tickets_count?: number;
  open_tickets_count?: number;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface SignupRequest {
  full_name: string;
  email: string;
  password: string;
}

export interface DashboardPayload {
  metrics: Metrics;
  incidents: Incident[];
  jira_tickets: JiraTicket[];
  emails: EmailLog[];
  employees: User[];
  terminal_snapshot: TerminalSnapshot | null;
  chroma_logs: ChromaLogEntry[];
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
  dashboard?: DashboardPayload;
}

export interface Diagnosis {
  root_cause: string;
  risk_level: RiskLevel | string;
  blast_radius: string;
  recommended_tool:
    | 'clear_cache'
    | 'restart_service'
    | 'reset_db_pool'
    | 'create_github_pr'
    | string;
  action_summary: string;
}

export interface JiraTicket {
  ticket_id: string;
  incident_id: string;
  title: string;
  description: string;
  severity: string;
  priority: string;
  status: string;
  assignee_id: number | null;
  assignee_name: string;
  assignee_email: string;
  sop_reference: string;
  url: string;
  created_at: string;
  updated_at: string;
}

export interface EmailLog {
  id: number;
  recipient_email: string;
  recipient_name: string;
  subject: string;
  body: string;
  delivery_mode: string;
  sent_at: string;
}

export interface TerminalSnapshot {
  timestamp: string;
  cpu_percent: number;
  memory_percent: number;
  disk_percent: number;
  error_rate_percent: number;
  active_alerts: number;
  terminal_log_count: number;
  host_os: string;
}

export interface TerminalLog {
  id: number;
  timestamp: string;
  service: string;
  level: string;
  message: string;
  cpu_percent: number;
  memory_percent: number;
  incident_id: string | null;
}

export interface TerminalMetricsResponse {
  snapshot: TerminalSnapshot;
  logs: TerminalLog[];
}

export interface ChromaLogEntry {
  id: string;
  document: string;
  incident_id: string;
  service: string;
  risk_level: string;
  status: string;
  jira_ticket_id: string;
  logged_at: string;
}

export interface Incident {
  id: string;
  timestamp: string;
  service: string;
  error_log: string;
  source?: string;
  matched_sop: string;
  diagnosis: Diagnosis;
  status: IncidentStatus | string;
  action_result: string;
  github_pr: string | null;
  email_notification: string;
  jira_ticket: JiraTicket | null;
  assigned_developer: string | null;
  terminal_snapshot: TerminalSnapshot | null;
}

export interface Metrics {
  status: 'HEALTHY' | 'ELEVATED ALERT' | 'CRITICAL ALERT' | string;
  resolved_count: number;
  mttr_saved_mins: number;
  revenue_protected_inr: number;
}

export interface SimulateRequest {
  scenario: ScenarioType;
}

export interface TerminalIngestRequest {
  service: string;
  log_line: string;
  level: string;
}

export interface ApprovalRequest {
  approved: boolean;
  save_to_kb: boolean;
}

export interface ScenarioOption {
  label: string;
  value: ScenarioType;
  service: string;
  riskHint: RiskLevel;
  description: string;
}

export interface ApprovalDecisionEvent {
  incidentId: string;
  approved: boolean;
  saveToKb: boolean;
}

export interface ManualResolveEvent {
  incidentId: string;
  resolutionNotes: string;
}

export interface ReassignTicketEvent {
  ticketId: string;
  employeeId: number;
}
