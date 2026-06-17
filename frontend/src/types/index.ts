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
  assigned_analyst_id: string | null;
  assigned_analyst_name: string | null;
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
  reference_number: string | null;
  narrative: string;
  risk_indicators: unknown[] | null;
  sar_payload: Record<string, unknown> | null;
  status: string;
  filing_priority: string | null;
  reviewed_by: string | null;
  rejection_reason: string | null;
  regulatory_deadline: string | null;
  submitted_at: string | null;
  filed_at: string | null;
  created_at: string;
}

export interface TimeseriesPoint {
  date: string;
  alerts: number;
  investigations: number;
}

export interface Timeseries {
  series: TimeseriesPoint[];
  days: number;
}

export interface SARPipeline {
  pipeline: { stage: string; count: number }[];
  total: number;
}

export interface Analyst {
  id: string;
  name: string;
  email: string;
  role: string;
}

export interface CaseNote {
  id: string;
  author_name: string;
  body: string;
  created_at: string | null;
}

export interface SimilarCase {
  investigation_id: string;
  customer_name: string;
  risk_score: number | null;
  risk_level: string | null;
  similarity: number;
}

export interface SimilarCases {
  method: string;
  similar: SimilarCase[];
}

export interface ClassMetrics {
  tp: number; fp: number; fn: number; tn: number;
  precision: number; recall: number; f1: number; support: number;
}

export interface EvaluationResult {
  per_class: Record<string, ClassMetrics>;
  macro: { precision: number; recall: number; f1: number };
  micro: { precision: number; recall: number; f1: number };
  sample_count: number;
  cases_evaluated: number;
  case_results: { customer_id: string; expected: string[]; predicted: string[]; caught: boolean }[];
}

export interface CopilotResponse {
  answer: string;
  tools_used: { tool: string; args: Record<string, unknown> }[];
  mode: string;
  degraded?: boolean;
}

export interface InvestigationEvent {
  type: string;
  agent?: string;
  label?: string;
  risk_score_so_far?: number | null;
  risk_score?: number | null;
  risk_level?: string | null;
  decision?: string | null;
  status?: string;
  customer_name?: string;
  error?: string;
  timestamp: string;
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

// Network graph types
export interface GraphNode {
  id: string;
  label: string;
  type: "subject" | "counterparty";
  risk_rating?: string;
  customer_type?: string;
  country?: string;
  bank?: string;
  transaction_count?: number;
  total_volume?: number;
}

export interface GraphEdge {
  id?: string;
  source: string;
  target: string;
  amount: number;
  currency: string;
  date: string;
  type: string;
  direction?: string;
}

export interface NetworkGraph {
  customer_id: string;
  customer_name: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  stats: {
    total_transactions: number;
    total_volume: number;
    unique_counterparties: number;
    inbound_volume: number;
    outbound_volume: number;
  };
}

export interface RiskDistribution {
  low: number;
  medium: number;
  high: number;
  critical: number;
}

export interface TypologySummary {
  typologies: { name: string; count: number }[];
  total_detected: number;
}

export interface VolumeStats {
  total_transactions: number;
  total_volume: number;
  total_customers: number;
  flagged_transactions: number;
  flagged_percentage: number;
}

export interface TransactionRecord {
  id: string;
  amount: number;
  currency: string;
  direction: string;
  transaction_type: string;
  counterparty_name: string | null;
  counterparty_bank: string | null;
  counterparty_country: string | null;
  channel: string | null;
  status: string;
  reference: string | null;
  transaction_date: string;
}
