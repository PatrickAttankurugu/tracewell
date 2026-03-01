"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle,
  Clock,
  Shield,
  FileSearch,
} from "lucide-react";
import { getInvestigation, getTimeline, approveInvestigation } from "@/lib/api";
import type { InvestigationDetail, AuditLog } from "@/types";

type TabId = "overview" | "findings" | "timeline";

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    pending: "bg-yellow-100 text-yellow-800",
    in_progress: "bg-blue-100 text-blue-800",
    completed: "bg-green-100 text-green-800",
    escalated: "bg-red-100 text-red-800",
  };
  return (
    <span
      className={`inline-flex rounded-full px-3 py-1 text-sm font-medium ${
        colors[status] || "bg-gray-100 text-gray-800"
      }`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

function RiskScoreGauge({ score }: { score: number | null }) {
  if (score == null) return <span className="text-gray-400">N/A</span>;
  const color =
    score >= 80
      ? "text-red-600"
      : score >= 60
      ? "text-orange-500"
      : score >= 40
      ? "text-yellow-500"
      : "text-green-600";
  return (
    <div className="flex items-center gap-2">
      <span className={`text-4xl font-bold ${color}`}>{score.toFixed(1)}</span>
      <span className="text-sm text-gray-500">/ 100</span>
    </div>
  );
}

export default function InvestigationDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;

  const [investigation, setInvestigation] =
    useState<InvestigationDetail | null>(null);
  const [timeline, setTimeline] = useState<AuditLog[]>([]);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [approving, setApproving] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        const [inv, tl] = await Promise.all([
          getInvestigation(id),
          getTimeline(id),
        ]);
        setInvestigation(inv);
        setTimeline(tl);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id]);

  async function handleApprove() {
    setApproving(true);
    try {
      await approveInvestigation(id);
      const inv = await getInvestigation(id);
      setInvestigation(inv);
    } catch (err) {
      alert(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setApproving(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-48 bg-gray-200 rounded animate-pulse" />
        <div className="h-64 bg-gray-200 rounded-lg animate-pulse" />
      </div>
    );
  }

  if (error || !investigation) {
    return (
      <div className="space-y-4">
        <button
          onClick={() => router.back()}
          className="flex items-center gap-2 text-sm text-gray-600 hover:text-gray-900"
        >
          <ArrowLeft size={16} /> Back
        </button>
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700 text-sm">
          {error || "Investigation not found"}
        </div>
      </div>
    );
  }

  const tabs: { id: TabId; label: string }[] = [
    { id: "overview", label: "Overview" },
    { id: "findings", label: `Findings (${investigation.findings.length})` },
    { id: "timeline", label: "Timeline" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <button
          onClick={() => router.back()}
          className="p-2 rounded-lg hover:bg-gray-200 transition-colors"
        >
          <ArrowLeft size={18} />
        </button>
        <div className="flex-1">
          <h1 className="text-2xl font-bold text-gray-900">
            Investigation Detail
          </h1>
          <p className="text-sm text-gray-500 font-mono mt-1">{id}</p>
        </div>
        <StatusBadge status={investigation.status} />
        {investigation.status !== "completed" && (
          <button
            onClick={handleApprove}
            disabled={approving}
            className="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50 transition-colors"
          >
            <CheckCircle size={16} />
            {approving ? "Approving..." : "Approve"}
          </button>
        )}
      </div>

      <div className="border-b border-gray-200">
        <nav className="flex gap-6">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`pb-3 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab.id
                  ? "border-blue-600 text-blue-600"
                  : "border-transparent text-gray-500 hover:text-gray-700"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      {activeTab === "overview" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
            <h3 className="text-sm font-medium text-gray-500 mb-3">
              Risk Score
            </h3>
            <RiskScoreGauge score={investigation.risk_score} />
            {investigation.risk_level && (
              <p className="mt-2 text-sm text-gray-500">
                Level:{" "}
                <span className="font-medium text-gray-900 capitalize">
                  {investigation.risk_level}
                </span>
              </p>
            )}
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
            <h3 className="text-sm font-medium text-gray-500 mb-3">Details</h3>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between">
                <dt className="text-gray-500">Alert ID</dt>
                <dd className="font-mono text-gray-900">
                  {investigation.alert_id.slice(0, 8)}...
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Customer</dt>
                <dd className="font-mono text-gray-900">
                  {investigation.customer_id.slice(0, 8)}...
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Started</dt>
                <dd className="text-gray-900">
                  {investigation.started_at
                    ? new Date(investigation.started_at).toLocaleString()
                    : "--"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Completed</dt>
                <dd className="text-gray-900">
                  {investigation.completed_at
                    ? new Date(investigation.completed_at).toLocaleString()
                    : "--"}
                </dd>
              </div>
            </dl>
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
            <h3 className="text-sm font-medium text-gray-500 mb-3">Summary</h3>
            {investigation.findings_summary ? (
              <pre className="text-xs text-gray-700 whitespace-pre-wrap">
                {JSON.stringify(investigation.findings_summary, null, 2)}
              </pre>
            ) : (
              <p className="text-sm text-gray-400">No summary available</p>
            )}
          </div>
        </div>
      )}

      {activeTab === "findings" && (
        <div className="space-y-4">
          {investigation.findings.length === 0 ? (
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-8 text-center text-gray-500 text-sm">
              No findings recorded yet
            </div>
          ) : (
            investigation.findings.map((finding) => (
              <div
                key={finding.id}
                className="bg-white rounded-lg shadow-sm border border-gray-200 p-6"
              >
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-3">
                    <div className="p-2 rounded-lg bg-blue-50">
                      <FileSearch size={18} className="text-blue-600" />
                    </div>
                    <div>
                      <h4 className="text-sm font-semibold text-gray-900 capitalize">
                        {finding.agent_type.replace(/_/g, " ")}
                      </h4>
                      <p className="text-xs text-gray-500">
                        {finding.finding_type.replace(/_/g, " ")}
                      </p>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-semibold text-gray-900">
                      {(finding.confidence_score * 100).toFixed(0)}%
                    </div>
                    <div className="text-xs text-gray-500">confidence</div>
                  </div>
                </div>
                {finding.evidence && (
                  <div className="bg-gray-50 rounded-lg p-4">
                    <pre className="text-xs text-gray-700 whitespace-pre-wrap overflow-auto max-h-48">
                      {JSON.stringify(finding.evidence, null, 2)}
                    </pre>
                  </div>
                )}
                <p className="mt-3 text-xs text-gray-400">
                  {new Date(finding.created_at).toLocaleString()}
                </p>
              </div>
            ))
          )}
        </div>
      )}

      {activeTab === "timeline" && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
          {timeline.length === 0 ? (
            <p className="text-center text-gray-500 text-sm py-4">
              No timeline events
            </p>
          ) : (
            <div className="relative">
              <div className="absolute left-4 top-0 bottom-0 w-px bg-gray-200" />
              <div className="space-y-6">
                {timeline.map((event) => (
                  <div key={event.id} className="flex gap-4 relative">
                    <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center z-10 shrink-0">
                      <Clock size={14} className="text-blue-600" />
                    </div>
                    <div className="flex-1 pb-2">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-gray-900">
                          {event.action.replace(/_/g, " ")}
                        </span>
                        <span className="inline-flex items-center gap-1 text-xs text-gray-500">
                          <Shield size={10} />
                          {event.agent}
                        </span>
                      </div>
                      <p className="text-xs text-gray-400 mt-1">
                        {new Date(event.timestamp).toLocaleString()}
                      </p>
                      {event.details && (
                        <div className="mt-2 text-xs text-gray-600 bg-gray-50 rounded p-2">
                          {JSON.stringify(event.details)}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
