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

// ---- Agent eval (backend/eval) ----

export interface EvalSummary {
  cases: number;
  passed: number;
  pass_rate: number | null;
  disposition_acceptable_rate: number | null;
  disposition_exact_rate: number | null;
  sar_recall: number | null;
  false_sar_rate: number | null;
  required_finding_recall: number | null;
  forbidden_finding_violations: number;
  tool_call_correctness: number | null;
  fallback_rate: number | null;
  llm_calls_per_case: number | null;
  llm_error_calls: number;
  mean_input_tokens: number | null;
  mean_output_tokens: number | null;
  tokens_estimated: boolean;
  mean_cost_usd: number | null;
  total_cost_usd: number;
  mean_latency_ms: number | null;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
  typology_detection: Record<
    string,
    { tp: number; fp: number; fn: number; support: number; precision: number | null; recall: number | null; f1: number | null }
  >;
}

export interface EvalRunInfo {
  case_set_note?: string;
  mode: string;
  provider: string;
  model: string | null;
  case_set: string;
  started_at: string;
  git_sha: string | null;
  note: string;
  label?: string;
}

export interface EvalRunListItem {
  name: string;
  run: EvalRunInfo;
  summary: EvalSummary;
}

export interface TraceLLMCall {
  agent: string;
  provider: string | null;
  model: string | null;
  outcome: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  tokens_estimated: boolean;
  cost_usd: number | null;
  error?: string;
}

export interface TraceToolCall {
  tool: string;
  args: unknown;
  result?: unknown;
  ok: boolean;
  latency_ms: number;
  error?: string;
}

export interface TraceStep {
  name: string;
  started_ms: number;
  ended_ms: number | null;
  latency_ms: number | null;
  error: string | null;
  fallback: boolean;
  fallback_reasons: string[];
  llm_calls: TraceLLMCall[];
  tool_calls: TraceToolCall[];
}

export interface EvalCheck {
  name: string;
  ok: boolean;
  detail: string;
}

export interface EvalCaseResult {
  id: string;
  title: string;
  rationale: string;
  expected: { disposition: string; acceptable: string[]; required_findings: string[]; forbidden_findings: string[] };
  actual: {
    disposition: string;
    risk_score: number | null;
    risk_level: string | null;
    findings: string[];
    risk_factors: string[];
    sar_drafted: boolean;
    sar_narrative: string;
  };
  checks: EvalCheck[];
  tool_checks: { tool: string; expected_args: Record<string, string>; ok: boolean; detail: string }[];
  passed: boolean;
  metrics: {
    latency_ms: number | null;
    llm_calls: number;
    llm_errors: number;
    input_tokens: number;
    output_tokens: number;
    tokens_estimated: boolean;
    cost_usd: number;
    llm_steps: number;
    fallback_steps: number;
    tool_calls: number;
  };
  trace: { run_id: string; total_ms: number | null; steps: TraceStep[] };
}

export interface EvalRun {
  run: EvalRunInfo;
  summary: EvalSummary;
  cases: EvalCaseResult[];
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
