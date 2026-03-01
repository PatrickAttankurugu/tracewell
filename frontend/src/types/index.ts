export interface Alert {
  id: string;
  type: string;
  source: string;
  customer_id: string;
  raw_data: Record<string, unknown> | null;
  priority: string;
  processed: boolean;
  created_at: string;
}

export interface AlertList {
  alerts: Alert[];
  total: number;
}

export interface Investigation {
  id: string;
  alert_id: string;
  customer_id: string;
  status: string;
  risk_score: number | null;
  risk_level: string | null;
  findings_summary: Record<string, unknown> | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface InvestigationList {
  investigations: Investigation[];
  total: number;
}

export interface Finding {
  id: string;
  investigation_id: string;
  agent_type: string;
  finding_type: string;
  evidence: Record<string, unknown> | null;
  confidence_score: number;
  created_at: string;
}

export interface InvestigationDetail extends Investigation {
  findings: Finding[];
}

export interface SARReport {
  id: string;
  investigation_id: string;
  narrative: string;
  risk_indicators: unknown[] | null;
  status: string;
  reviewed_by: string | null;
  submitted_at: string | null;
  created_at: string;
}

export interface Customer {
  id: string;
  name: string;
  customer_type: string;
  jurisdiction: string | null;
  risk_rating: string;
  kyc_data: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface DashboardStats {
  total_alerts: number;
  pending_investigations: number;
  completed_investigations: number;
  escalated_cases: number;
  sar_reports_filed: number;
  average_risk_score: number | null;
}

export interface AuditLog {
  id: string;
  action: string;
  agent: string;
  details: Record<string, unknown> | null;
  timestamp: string;
}
