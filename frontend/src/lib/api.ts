// Empty string => same-origin relative requests (production behind nginx).
// `??` (not `||`) so an explicit "" is preserved instead of falling back to localhost.
const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function fetchAPI<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
    ...options,
  });

  if (!res.ok) {
    const error = await res.text();
    throw new Error(`API Error ${res.status}: ${error}`);
  }

  return res.json();
}

// Dashboard
export async function getStats() {
  return fetchAPI<import("@/types").DashboardStats>("/api/v1/dashboard/stats");
}

export async function getRecentActivity() {
  return fetchAPI<import("@/types").AuditLog[]>("/api/v1/dashboard/recent");
}

export async function getRiskDistribution() {
  return fetchAPI<import("@/types").RiskDistribution>("/api/v1/dashboard/risk-distribution");
}

export async function getTypologySummary() {
  return fetchAPI<import("@/types").TypologySummary>("/api/v1/dashboard/typology-summary");
}

export async function getVolumeStats() {
  return fetchAPI<import("@/types").VolumeStats>("/api/v1/dashboard/volume-stats");
}

export async function getTimeseries(days = 30) {
  return fetchAPI<import("@/types").Timeseries>(`/api/v1/dashboard/timeseries?days=${days}`);
}

export async function getSARPipeline() {
  return fetchAPI<import("@/types").SARPipeline>("/api/v1/dashboard/sar-pipeline");
}

// Investigations
export async function getInvestigations(params?: {
  skip?: number;
  limit?: number;
  status?: string;
  risk_level?: string;
}) {
  const searchParams = new URLSearchParams();
  if (params?.skip) searchParams.set("skip", String(params.skip));
  if (params?.limit) searchParams.set("limit", String(params.limit));
  if (params?.status) searchParams.set("status", params.status);
  if (params?.risk_level) searchParams.set("risk_level", params.risk_level);
  const qs = searchParams.toString();
  return fetchAPI<import("@/types").InvestigationList>(
    `/api/v1/investigations/${qs ? `?${qs}` : ""}`
  );
}

export async function getInvestigation(id: string) {
  return fetchAPI<import("@/types").InvestigationDetail>(
    `/api/v1/investigations/${id}`
  );
}

export async function approveInvestigation(id: string) {
  return fetchAPI<{ status: string; investigation_id: string }>(
    `/api/v1/investigations/${id}/approve`,
    { method: "POST" }
  );
}

export async function getTimeline(investigationId: string) {
  return fetchAPI<import("@/types").AuditLog[]>(
    `/api/v1/investigations/${investigationId}/timeline`
  );
}

export async function runInvestigation(id: string) {
  return fetchAPI<{ status: string; investigation_id: string }>(
    `/api/v1/investigations/${id}/run`,
    { method: "POST" }
  );
}

export async function assignInvestigation(id: string, analyst_name: string, analyst_id?: string) {
  return fetchAPI<import("@/types").Investigation>(
    `/api/v1/investigations/${id}/assign`,
    { method: "POST", body: JSON.stringify({ analyst_name, analyst_id }) }
  );
}

export async function getNotes(investigationId: string) {
  return fetchAPI<import("@/types").CaseNote[]>(
    `/api/v1/investigations/${investigationId}/notes`
  );
}

export async function addNote(investigationId: string, body: string, author_name = "Analyst") {
  return fetchAPI<import("@/types").CaseNote>(
    `/api/v1/investigations/${investigationId}/notes`,
    { method: "POST", body: JSON.stringify({ body, author_name }) }
  );
}

export async function getAnalysts() {
  return fetchAPI<import("@/types").Analyst[]>("/api/v1/analysts/");
}

export async function getSimilarCases(investigationId: string) {
  return fetchAPI<import("@/types").SimilarCases>(
    `/api/v1/investigations/${investigationId}/similar`
  );
}

// Agent eval
export async function listEvalRuns() {
  return fetchAPI<{ runs: import("@/types").EvalRunListItem[] }>("/api/v1/evaluation/runs");
}

export async function getEvalRun(name: string) {
  return fetchAPI<import("@/types").EvalRun>(`/api/v1/evaluation/runs/${encodeURIComponent(name)}`);
}

// Copilot
export async function copilotChat(message: string, history: { role: string; content: string }[]) {
  return fetchAPI<import("@/types").CopilotResponse>("/api/v1/copilot/chat", {
    method: "POST",
    body: JSON.stringify({ message, history }),
  });
}

// SAR PDF download URL (same-origin or API base)
export function sarPdfUrl(sarId: string): string {
  const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  return `${base}/api/v1/sar/${sarId}/pdf`;
}

// Open a WebSocket to stream live investigation progress. Derives ws(s):// from
// the API base (or the current origin when same-origin in production).
export function investigationSocket(investigationId: string): WebSocket {
  let base = BASE_URL;
  if (!base && typeof window !== "undefined") base = window.location.origin;
  const wsBase = base.replace(/^http/, "ws");
  return new WebSocket(`${wsBase}/ws/investigations/${investigationId}`);
}

// Alerts
export async function getAlerts(params?: { skip?: number; limit?: number }) {
  const searchParams = new URLSearchParams();
  if (params?.skip) searchParams.set("skip", String(params.skip));
  if (params?.limit) searchParams.set("limit", String(params.limit));
  const qs = searchParams.toString();
  return fetchAPI<import("@/types").AlertList>(
    `/api/v1/alerts/${qs ? `?${qs}` : ""}`
  );
}

export async function createAlert(data: {
  type: string;
  source: string;
  customer_id: string;
  priority?: string;
  raw_data?: Record<string, unknown>;
}) {
  return fetchAPI<import("@/types").Alert>("/api/v1/alerts/", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

// SAR Reports
export async function getSARs() {
  return fetchAPI<import("@/types").SARReport[]>("/api/v1/sar/");
}

export async function getSAR(id: string) {
  return fetchAPI<import("@/types").SARReport>(`/api/v1/sar/${id}`);
}

export async function generateSAR(investigationId: string) {
  return fetchAPI<import("@/types").SARReport>(
    `/api/v1/sar/generate/${investigationId}`,
    { method: "POST" }
  );
}

type SARAction = "submit" | "approve" | "file" | "reject";

export async function sarLifecycle(sarId: string, action: SARAction, opts?: { actor?: string; reason?: string }) {
  return fetchAPI<import("@/types").SARReport>(`/api/v1/sar/${sarId}/${action}`, {
    method: "POST",
    body: JSON.stringify({ actor: opts?.actor ?? "Demo Analyst", reason: opts?.reason }),
  });
}

// Customers
export async function getCustomers() {
  return fetchAPI<import("@/types").Customer[]>("/api/v1/customers/");
}

export async function createCustomer(data: {
  name: string;
  customer_type?: string;
  jurisdiction?: string;
  risk_rating?: string;
}) {
  return fetchAPI<import("@/types").Customer>("/api/v1/customers/", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

// Network Analysis
export async function getCustomerGraph(customerId: string) {
  return fetchAPI<import("@/types").NetworkGraph>(
    `/api/v1/network/graph/${customerId}`
  );
}

export async function getCustomerTransactions(customerId: string) {
  return fetchAPI<{
    transactions: import("@/types").TransactionRecord[];
    total: number;
  }>(`/api/v1/network/transactions/${customerId}`);
}

export async function getInvestigationGraph(investigationId: string) {
  return fetchAPI<{
    graph: { nodes: import("@/types").GraphNode[]; edges: import("@/types").GraphEdge[] };
    typologies: Record<string, unknown>[];
    network_stats: Record<string, unknown>;
    risk_contribution: number;
  }>(`/api/v1/network/investigation/${investigationId}/graph`);
}

// Admin
export async function seedDatabase() {
  return fetchAPI<{ status: string; message: string }>("/api/v1/seed", {
    method: "POST",
  });
}
