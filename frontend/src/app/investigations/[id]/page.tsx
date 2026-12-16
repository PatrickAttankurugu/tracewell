"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle,
  Clock,
  Shield,
  FileSearch,
  Network,
  AlertTriangle,
  ChevronRight,
  Brain,
  MessageSquarePlus,
} from "lucide-react";
import {
  getInvestigation, getTimeline, approveInvestigation,
  getNotes, addNote, generateSAR, getSimilarCases,
} from "@/lib/api";
import type { InvestigationDetail, AuditLog, Finding, CaseNote, SimilarCases } from "@/types";
import LiveInvestigationTheater from "@/components/LiveInvestigationTheater";
import RiskWaterfall from "@/components/RiskWaterfall";
import Link from "next/link";
import { toast } from "sonner";

type TabId = "overview" | "findings" | "explainability" | "timeline";

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    pending: "bg-yellow-100 text-yellow-800",
    in_progress: "bg-blue-100 text-blue-800",
    completed: "bg-green-100 text-green-800",
    escalated: "bg-red-100 text-red-800",
    closed: "bg-gray-100 text-gray-600",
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
    score >= 75
      ? "text-red-600"
      : score >= 50
      ? "text-orange-500"
      : score >= 25
      ? "text-yellow-500"
      : "text-green-600";
  const bgColor =
    score >= 75
      ? "bg-red-100"
      : score >= 50
      ? "bg-orange-100"
      : score >= 25
      ? "bg-yellow-100"
      : "bg-green-100";

  return (
    <div className="flex items-center gap-4">
      <div className={`relative w-24 h-24 rounded-full ${bgColor} flex items-center justify-center`}>
        <span className={`text-3xl font-bold ${color}`}>{score.toFixed(0)}</span>
        <svg className="absolute inset-0 w-24 h-24 -rotate-90" viewBox="0 0 100 100">
          <circle cx="50" cy="50" r="42" fill="none" stroke="#e5e7eb" strokeWidth="6" />
          <circle
            cx="50" cy="50" r="42" fill="none"
            stroke={score >= 75 ? "#dc2626" : score >= 50 ? "#f97316" : score >= 25 ? "#eab308" : "#22c55e"}
            strokeWidth="6"
            strokeDasharray={`${(score / 100) * 264} 264`}
            strokeLinecap="round"
          />
        </svg>
      </div>
      <div>
        <p className="text-sm text-gray-500">Risk Score</p>
        <p className={`text-lg font-bold ${color}`}>
          {score >= 75 ? "Critical" : score >= 50 ? "High" : score >= 25 ? "Medium" : "Low"}
        </p>
      </div>
    </div>
  );
}

function ReasoningChain({ chain }: { chain: string[] }) {
  if (!chain || chain.length === 0) return null;

  const getIcon = (step: string) => {
    if (step.startsWith("CRITICAL")) return <AlertTriangle size={14} className="text-red-500" />;
    if (step.startsWith("HIGH")) return <Shield size={14} className="text-orange-500" />;
    if (step.startsWith("MEDIUM")) return <Shield size={14} className="text-yellow-500" />;
    if (step.startsWith("CLEAR")) return <CheckCircle size={14} className="text-green-500" />;
    if (step.startsWith("FINAL")) return <Brain size={14} className="text-blue-600" />;
    return <ChevronRight size={14} className="text-gray-400" />;
  };

  const getColor = (step: string) => {
    if (step.startsWith("CRITICAL")) return "border-red-200 bg-red-50";
    if (step.startsWith("HIGH")) return "border-orange-200 bg-orange-50";
    if (step.startsWith("MEDIUM")) return "border-yellow-200 bg-yellow-50";
    if (step.startsWith("CLEAR")) return "border-green-200 bg-green-50";
    if (step.startsWith("FINAL")) return "border-blue-200 bg-blue-50";
    return "border-gray-200 bg-gray-50";
  };

  return (
    <div className="space-y-2">
      {chain.map((step, i) => (
        <div
          key={i}
          className={`flex items-start gap-3 p-3 rounded-lg border ${getColor(step)}`}
        >
          <div className="mt-0.5">{getIcon(step)}</div>
          <p className="text-sm text-gray-700 flex-1">{step}</p>
          <span className="text-xs text-gray-400 shrink-0">Step {i + 1}</span>
        </div>
      ))}
    </div>
  );
}

function RiskFactorPanel({ factors }: { factors: Array<Record<string, unknown>> }) {
  if (!factors || factors.length === 0) return null;

  const categoryIcons: Record<string, React.ReactNode> = {
    watchlist: <Shield size={14} className="text-red-500" />,
    document: <FileSearch size={14} className="text-orange-500" />,
    regulatory: <Brain size={14} className="text-blue-500" />,
    network_analysis: <Network size={14} className="text-purple-500" />,
    alert: <AlertTriangle size={14} className="text-yellow-500" />,
  };

  const severityColors: Record<string, string> = {
    critical: "bg-red-100 text-red-700",
    high: "bg-orange-100 text-orange-700",
    medium: "bg-yellow-100 text-yellow-700",
    low: "bg-green-100 text-green-700",
  };

  return (
    <div className="space-y-3">
      {factors.map((factor, i) => (
        <div
          key={i}
          className="bg-white border border-gray-200 rounded-lg p-4"
        >
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-2">
              {categoryIcons[String(factor.category)] || <Shield size={14} className="text-gray-400" />}
              <span className="text-sm font-semibold text-gray-900">
                {String(factor.factor)}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <span className={`text-xs px-2 py-0.5 rounded-full ${severityColors[String(factor.severity)] || "bg-gray-100 text-gray-600"}`}>
                {String(factor.severity)}
              </span>
              <span className="text-xs font-mono text-gray-500">
                +{String(factor.weight)} pts
              </span>
            </div>
          </div>
          <p className="text-xs text-gray-600">{String(factor.evidence)}</p>
        </div>
      ))}
    </div>
  );
}

function AgentFindingCard({ finding }: { finding: Finding }) {
  const [expanded, setExpanded] = useState(false);

  const agentIcons: Record<string, React.ReactNode> = {
    research: <Shield size={18} className="text-blue-600" />,
    document_analysis: <FileSearch size={18} className="text-orange-600" />,
    regulatory: <Brain size={18} className="text-green-600" />,
    network_analysis: <Network size={18} className="text-purple-600" />,
    risk_assessment: <AlertTriangle size={18} className="text-red-600" />,
  };

  const agentColors: Record<string, string> = {
    research: "bg-blue-50",
    document_analysis: "bg-orange-50",
    regulatory: "bg-green-50",
    network_analysis: "bg-purple-50",
    risk_assessment: "bg-red-50",
  };

  // Extract key info from evidence
  const evidence = finding.evidence || {};
  const typologies = (evidence as Record<string, unknown>).typologies_detected as Array<Record<string, unknown>> | undefined;
  const networkStats = (evidence as Record<string, unknown>).network_stats as Record<string, unknown> | undefined;

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 overflow-hidden">
      <div
        className="p-4 flex items-center justify-between cursor-pointer hover:bg-gray-50"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-lg ${agentColors[finding.agent_type] || "bg-gray-50"}`}>
            {agentIcons[finding.agent_type] || <FileSearch size={18} className="text-gray-600" />}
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
        <div className="flex items-center gap-3">
          {finding.agent_type === "network_analysis" && typologies && typologies.length > 0 && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-purple-100 text-purple-700">
              {typologies.length} typolog{typologies.length !== 1 ? "ies" : "y"}
            </span>
          )}
          <div className="text-right">
            <div className="text-sm font-semibold text-gray-900">
              {(finding.confidence_score * 100).toFixed(0)}%
            </div>
            <div className="text-xs text-gray-500">confidence</div>
          </div>
        </div>
      </div>

      {expanded && (
        <div className="border-t border-gray-100 p-4 bg-gray-50 space-y-3">
          {/* Network analysis special rendering */}
          {finding.agent_type === "network_analysis" && typologies && (
            <div className="space-y-2">
              <h5 className="text-xs font-medium text-gray-500 uppercase">
                Detected Typologies
              </h5>
              {typologies.map((t, i) => (
                <div
                  key={i}
                  className={`p-3 rounded-lg border ${
                    t.detected
                      ? "border-red-200 bg-red-50"
                      : "border-gray-200 bg-white"
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-sm font-medium text-gray-900 capitalize">
                      {String(t.typology).replace(/_/g, " ")}
                    </span>
                    <span
                      className={`text-xs px-2 py-0.5 rounded-full ${
                        t.severity === "critical"
                          ? "bg-red-100 text-red-700"
                          : t.severity === "high"
                          ? "bg-orange-100 text-orange-700"
                          : "bg-yellow-100 text-yellow-700"
                      }`}
                    >
                      {String(t.severity)}
                    </span>
                  </div>
                  <p className="text-xs text-gray-600">
                    {String(t.description)}
                  </p>
                  {!!t.regulatory_reference && (
                    <p className="text-xs text-blue-600 mt-1">
                      Ref: {String(t.regulatory_reference)}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Network stats */}
          {finding.agent_type === "network_analysis" && networkStats && (
            <div>
              <h5 className="text-xs font-medium text-gray-500 uppercase mb-2">
                Network Statistics
              </h5>
              <div className="grid grid-cols-3 gap-2 text-center">
                {Object.entries(networkStats).map(([key, val]) => (
                  <div key={key} className="bg-white p-2 rounded border border-gray-200">
                    <p className="text-xs text-gray-500">{key.replace(/_/g, " ")}</p>
                    <p className="text-sm font-semibold text-gray-900">
                      {typeof val === "number" ? (val > 10000 ? `${(val / 1000000).toFixed(1)}M` : val) : String(val)}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* General evidence */}
          {finding.agent_type !== "network_analysis" && (
            <div className="bg-white rounded-lg p-3 border border-gray-200">
              <pre className="text-xs text-gray-700 whitespace-pre-wrap overflow-auto max-h-48">
                {JSON.stringify(finding.evidence, null, 2)}
              </pre>
            </div>
          )}

          <p className="text-xs text-gray-400">
            {new Date(finding.created_at).toLocaleString()}
          </p>
        </div>
      )}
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
  const [notes, setNotes] = useState<CaseNote[]>([]);
  const [noteText, setNoteText] = useState("");
  const [savingNote, setSavingNote] = useState(false);
  const [similar, setSimilar] = useState<SimilarCases | null>(null);

  const load = useCallback(async () => {
    try {
      const inv = await getInvestigation(id);
      setInvestigation(inv);
      try {
        const [tl, ns, sim] = await Promise.all([getTimeline(id), getNotes(id), getSimilarCases(id)]);
        setTimeline(tl);
        setNotes(ns);
        setSimilar(sim);
      } catch {
        // Timeline/notes/similar are best-effort
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleApprove() {
    setApproving(true);
    try {
      await approveInvestigation(id);
      await load();
      toast.success("Investigation approved");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setApproving(false);
    }
  }

  const [generatingSar, setGeneratingSar] = useState(false);
  async function handleGenerateSar() {
    setGeneratingSar(true);
    try {
      const sar = await generateSAR(id);
      toast.success(`SAR ${sar.reference_number ?? "draft"} generated`);
      router.push("/sar");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "SAR generation failed");
    } finally {
      setGeneratingSar(false);
    }
  }

  async function handleAddNote() {
    if (!noteText.trim()) return;
    setSavingNote(true);
    try {
      await addNote(id, noteText.trim(), "Demo Analyst");
      setNoteText("");
      const ns = await getNotes(id);
      setNotes(ns);
      toast.success("Note added");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to add note");
    } finally {
      setSavingNote(false);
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

  const summary = investigation.findings_summary as Record<string, unknown> | null;
  const riskFactors = (summary?.risk_factors as Array<Record<string, unknown>>) || [];
  const reasoningChain = (summary?.reasoning_chain as string[]) || [];
  const typologiesDetected = (summary?.typologies_detected as string[]) || [];

  const tabs: { id: TabId; label: string }[] = [
    { id: "overview", label: "Overview" },
    { id: "findings", label: `Findings (${investigation.findings.length})` },
    { id: "explainability", label: "AI Reasoning" },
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
        {(investigation.risk_level === "high" || investigation.risk_level === "critical") && (
          <button
            onClick={handleGenerateSar}
            disabled={generatingSar}
            className="flex items-center gap-2 px-4 py-2 bg-emerald-600 text-white rounded-lg text-sm font-medium hover:bg-emerald-700 disabled:opacity-50 transition-colors"
          >
            <Shield size={16} />
            {generatingSar ? "Generating..." : "Generate SAR"}
          </button>
        )}
        {investigation.status === "escalated" && (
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

      <LiveInvestigationTheater investigationId={id} onComplete={load} />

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
            <RiskScoreGauge score={investigation.risk_score} />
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
                <dt className="text-gray-500">Decision</dt>
                <dd className="font-semibold text-gray-900 capitalize">
                  {String(summary?.decision || "--")}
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
            </dl>
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
            <h3 className="text-sm font-medium text-gray-500 mb-3">Typologies</h3>
            {typologiesDetected.length > 0 ? (
              <div className="space-y-2">
                {typologiesDetected.map((t, i) => (
                  <div
                    key={i}
                    className="flex items-center gap-2 p-2 rounded-lg bg-red-50 border border-red-200"
                  >
                    <AlertTriangle size={14} className="text-red-500" />
                    <span className="text-sm text-red-700 capitalize">
                      {t.replace(/_/g, " ")}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-gray-400">No typologies detected</p>
            )}
            {!!summary?.summary && (
              <p className="mt-3 text-xs text-gray-600">
                {String(summary.summary)}
              </p>
            )}
          </div>
        </div>
      )}

      {activeTab === "findings" && (
        <div className="space-y-3">
          {investigation.findings.length === 0 ? (
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-8 text-center text-gray-500 text-sm">
              No findings recorded yet
            </div>
          ) : (
            investigation.findings.map((finding) => (
              <AgentFindingCard key={finding.id} finding={finding} />
            ))
          )}
        </div>
      )}

      {activeTab === "explainability" && (
        <div className="space-y-6">
          <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-6">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-4 flex items-center gap-2">
              <Shield size={16} className="text-blue-600" />
              Risk Score Attribution
            </h3>
            <p className="text-xs text-gray-500 mb-4">
              How each weighted factor accumulates into the composite risk score: the explainability
              view an auditor needs to see exactly why this case scored as it did.
            </p>
            <RiskWaterfall
              factors={riskFactors as Parameters<typeof RiskWaterfall>[0]["factors"]}
              finalScore={investigation.risk_score}
            />
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
            <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <Brain size={16} className="text-blue-600" />
              AI Reasoning Chain
            </h3>
            <p className="text-xs text-gray-500 mb-4">
              Step-by-step explanation of how the risk score was calculated.
              Each step shows the evidence evaluated and its contribution to the final score.
            </p>
            {reasoningChain.length > 0 ? (
              <ReasoningChain chain={reasoningChain} />
            ) : (
              <p className="text-sm text-gray-400">
                No reasoning chain available. Run the investigation to generate explainable results.
              </p>
            )}
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
            <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <Shield size={16} className="text-orange-600" />
              Risk Factor Breakdown
            </h3>
            <p className="text-xs text-gray-500 mb-4">
              Individual risk factors contributing to the composite risk score.
              Each factor is categorized and weighted based on its severity.
            </p>
            {riskFactors.length > 0 ? (
              <RiskFactorPanel factors={riskFactors} />
            ) : (
              <p className="text-sm text-gray-400">
                No risk factors available.
              </p>
            )}
          </div>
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

      {/* Similar past cases: semantic precedent matching */}
      {similar && similar.similar.length > 0 && (
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-1 flex items-center gap-2">
            <Network size={16} className="text-indigo-600" />
            Similar Past Cases
          </h3>
          <p className="text-[11px] text-gray-500 mb-4">
            Precedent matching via {similar.method === "gemini-embeddings" ? "Gemini embeddings" : "lexical similarity"}: cases with comparable risk profiles.
          </p>
          <div className="space-y-2">
            {similar.similar.map((s) => (
              <Link key={s.investigation_id} href={`/investigations/${s.investigation_id}`}
                className="flex items-center justify-between p-3 rounded-lg border border-gray-100 dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700/50 transition-colors">
                <div>
                  <p className="text-sm font-medium text-gray-900 dark:text-gray-200">{s.customer_name}</p>
                  <p className="text-xs text-gray-500">risk {s.risk_score ?? "n/a"}/100 · {s.risk_level ?? "n/a"}</p>
                </div>
                <span className="text-xs font-semibold text-indigo-600 bg-indigo-50 dark:bg-indigo-900/30 px-2 py-1 rounded-full">
                  {Math.round(s.similarity * 100)}% match
                </span>
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Case notes: analyst journal (compliance system of record) */}
      <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
        <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-4 flex items-center gap-2">
          <MessageSquarePlus size={16} className="text-blue-600" />
          Case Notes
          {notes.length > 0 && (
            <span className="ml-auto text-xs text-gray-500">{notes.length}</span>
          )}
        </h3>
        <div className="flex gap-2 mb-4">
          <input
            value={noteText}
            onChange={(e) => setNoteText(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleAddNote()}
            placeholder="Add an investigator note..."
            className="flex-1 rounded-lg border border-gray-300 dark:border-slate-600 dark:bg-slate-900 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <button
            onClick={handleAddNote}
            disabled={savingNote || !noteText.trim()}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            {savingNote ? "Saving..." : "Add"}
          </button>
        </div>
        {notes.length === 0 ? (
          <p className="text-sm text-gray-400">No notes yet.</p>
        ) : (
          <div className="space-y-3">
            {notes.map((n) => (
              <div key={n.id} className="border-l-2 border-blue-200 pl-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-gray-900 dark:text-gray-100">{n.author_name}</span>
                  <span className="text-xs text-gray-400">
                    {n.created_at ? new Date(n.created_at).toLocaleString() : ""}
                  </span>
                </div>
                <p className="text-sm text-gray-600 dark:text-gray-300 mt-0.5">{n.body}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
