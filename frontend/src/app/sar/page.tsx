"use client";

import { useEffect, useState } from "react";
import { FileText, Send, ChevronDown, ChevronUp, CheckCircle2, Landmark, XCircle, Clock, Download } from "lucide-react";
import { getSARs, sarLifecycle, sarPdfUrl } from "@/lib/api";
import type { SARReport } from "@/types";
import { toast } from "sonner";

function SARStatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    draft: "bg-gray-100 text-gray-800",
    under_review: "bg-yellow-100 text-yellow-800",
    approved: "bg-purple-100 text-purple-800",
    submitted: "bg-blue-100 text-blue-800",
    filed: "bg-green-100 text-green-800",
    rejected: "bg-red-100 text-red-800",
  };
  return (
    <span className={`inline-flex rounded-full px-2 py-1 text-xs font-medium ${colors[status] || "bg-gray-100 text-gray-800"}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

function PriorityBadge({ priority }: { priority: string | null }) {
  if (!priority) return null;
  const colors: Record<string, string> = {
    urgent: "bg-red-100 text-red-700",
    expedited: "bg-orange-100 text-orange-700",
    routine: "bg-gray-100 text-gray-600",
  };
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${colors[priority] || "bg-gray-100"}`}>
      {priority}
    </span>
  );
}

function DeadlineChip({ deadline, status }: { deadline: string | null; status: string }) {
  if (!deadline || status === "filed" || status === "rejected") return null;
  const ms = new Date(deadline).getTime() - Date.now();
  const hrs = Math.round(ms / 3.6e6);
  const overdue = ms < 0;
  return (
    <span className={`inline-flex items-center gap-1 text-[11px] font-medium ${overdue ? "text-red-600" : "text-amber-600"}`}>
      <Clock size={12} />
      {overdue ? "Filing overdue" : `Due in ${hrs}h`}
    </span>
  );
}

export default function SARQueuePage() {
  const [sars, setSARs] = useState<SARReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => { loadSARs(); }, []);

  async function loadSARs() {
    try {
      setSARs(await getSARs());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load SARs");
    } finally {
      setLoading(false);
    }
  }

  async function act(sar: SARReport, action: "submit" | "approve" | "file" | "reject") {
    setBusy(sar.id + action);
    try {
      await sarLifecycle(sar.id, action, action === "reject" ? { reason: "Returned for revision" } : undefined);
      toast.success(`SAR ${action === "file" ? "filed with NFIU" : action + "d"}`);
      await loadSARs();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : `${action} failed`);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">SAR Queue</h1>
          <p className="text-sm text-gray-500 mt-1">
            Suspicious Activity Reports — maker/checker filing workflow
          </p>
        </div>
        <div className="flex items-center gap-2 text-sm text-gray-500">
          <FileText size={16} />
          {sars.length} report{sars.length !== 1 ? "s" : ""}
        </div>
      </div>

      {loading ? (
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-8 text-center text-gray-500 text-sm animate-pulse">
          Loading SAR reports...
        </div>
      ) : error ? (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700 text-sm">{error}</div>
      ) : sars.length === 0 ? (
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-8 text-center text-gray-500 text-sm">
          No SAR reports yet. Run an investigation that breaches the SAR threshold, then generate a report from its detail page.
        </div>
      ) : (
        <div className="space-y-3">
          {sars.map((sar) => (
            <div key={sar.id} className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 overflow-hidden">
              <div
                className="px-6 py-4 flex items-center justify-between cursor-pointer hover:bg-gray-50 dark:hover:bg-slate-700/50 transition-colors"
                onClick={() => setExpandedId(expandedId === sar.id ? null : sar.id)}
              >
                <div className="flex items-center gap-4">
                  <div className="p-2 rounded-lg bg-blue-50 dark:bg-blue-900/30">
                    <FileText size={18} className="text-blue-600" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-gray-900 dark:text-gray-100">
                      {sar.reference_number || "SAR Report"}
                    </p>
                    <p className="text-xs text-gray-500 font-mono">
                      Investigation {sar.investigation_id.slice(0, 8)}...
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <DeadlineChip deadline={sar.regulatory_deadline} status={sar.status} />
                  <PriorityBadge priority={sar.filing_priority} />
                  <SARStatusBadge status={sar.status} />
                  {expandedId === sar.id ? <ChevronUp size={16} className="text-gray-400" /> : <ChevronDown size={16} className="text-gray-400" />}
                </div>
              </div>

              {expandedId === sar.id && (
                <div className="px-6 py-4 border-t border-gray-100 dark:border-slate-700 bg-gray-50 dark:bg-slate-900/40">
                  <div className="space-y-4">
                    <div>
                      <h4 className="text-xs font-medium text-gray-500 uppercase mb-2">Narrative</h4>
                      <p className="text-sm text-gray-700 dark:text-gray-300 whitespace-pre-wrap leading-relaxed">{sar.narrative}</p>
                    </div>

                    {sar.risk_indicators && sar.risk_indicators.length > 0 && (
                      <div>
                        <h4 className="text-xs font-medium text-gray-500 uppercase mb-2">Risk Indicators</h4>
                        <ul className="list-disc list-inside text-sm text-gray-700 dark:text-gray-300 space-y-1">
                          {sar.risk_indicators.map((indicator, i) => <li key={i}>{String(indicator)}</li>)}
                        </ul>
                      </div>
                    )}

                    {sar.rejection_reason && (
                      <div className="text-sm text-red-600">Rejected: {sar.rejection_reason}</div>
                    )}

                    <div className="flex flex-wrap items-center gap-4 text-xs text-gray-500">
                      {sar.reviewed_by && <span>Reviewed by: {sar.reviewed_by}</span>}
                      {sar.filed_at && <span>Filed: {new Date(sar.filed_at).toLocaleString()}</span>}
                    </div>

                    {/* Maker/checker lifecycle actions */}
                    <div className="flex flex-wrap gap-2 pt-1">
                      <a
                        href={sarPdfUrl(sar.id)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex items-center gap-2 px-4 py-2 bg-white dark:bg-slate-700 border border-gray-300 dark:border-slate-600 text-gray-700 dark:text-gray-200 rounded-lg text-sm font-medium hover:bg-gray-50 dark:hover:bg-slate-600"
                      >
                        <Download size={14} /> Download PDF
                      </a>
                      {sar.status === "draft" && (
                        <button onClick={() => act(sar, "submit")} disabled={!!busy}
                          className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50">
                          <Send size={14} /> Submit for Review
                        </button>
                      )}
                      {sar.status === "under_review" && (
                        <>
                          <button onClick={() => act(sar, "approve")} disabled={!!busy}
                            className="flex items-center gap-2 px-4 py-2 bg-purple-600 text-white rounded-lg text-sm font-medium hover:bg-purple-700 disabled:opacity-50">
                            <CheckCircle2 size={14} /> Approve
                          </button>
                          <button onClick={() => act(sar, "reject")} disabled={!!busy}
                            className="flex items-center gap-2 px-4 py-2 bg-white border border-red-300 text-red-600 rounded-lg text-sm font-medium hover:bg-red-50 disabled:opacity-50">
                            <XCircle size={14} /> Reject
                          </button>
                        </>
                      )}
                      {sar.status === "approved" && (
                        <button onClick={() => act(sar, "file")} disabled={!!busy}
                          className="flex items-center gap-2 px-4 py-2 bg-emerald-600 text-white rounded-lg text-sm font-medium hover:bg-emerald-700 disabled:opacity-50">
                          <Landmark size={14} /> File with NFIU
                        </button>
                      )}
                      {sar.status === "filed" && (
                        <span className="flex items-center gap-2 text-sm text-emerald-600 font-medium">
                          <CheckCircle2 size={14} /> Filed with regulator
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
