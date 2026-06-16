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

export async function submitSAR(data: {
  investigation_id: string;
  narrative: string;
  risk_indicators?: unknown[];
}) {
  return fetchAPI<import("@/types").SARReport>("/api/v1/sar/", {
    method: "POST",
    body: JSON.stringify(data),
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
