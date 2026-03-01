"use client";

import { useEffect, useState } from "react";
import { FileText, Send, ChevronDown, ChevronUp } from "lucide-react";
import { getSARs, submitSAR } from "@/lib/api";
import type { SARReport } from "@/types";

function SARStatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    draft: "bg-gray-100 text-gray-800",
    pending_review: "bg-yellow-100 text-yellow-800",
    submitted: "bg-blue-100 text-blue-800",
    filed: "bg-green-100 text-green-800",
    rejected: "bg-red-100 text-red-800",
  };
  return (
    <span
      className={`inline-flex rounded-full px-2 py-1 text-xs font-medium ${
        colors[status] || "bg-gray-100 text-gray-800"
      }`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

export default function SARQueuePage() {
  const [sars, setSARs] = useState<SARReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<string | null>(null);

  useEffect(() => {
    loadSARs();
  }, []);

  async function loadSARs() {
    try {
      const data = await getSARs();
      setSARs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load SARs");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(sar: SARReport) {
    setSubmitting(sar.id);
    try {
      await submitSAR({
        investigation_id: sar.investigation_id,
        narrative: sar.narrative,
        risk_indicators: sar.risk_indicators || [],
      });
      await loadSARs();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setSubmitting(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">SAR Queue</h1>
          <p className="text-sm text-gray-500 mt-1">
            Suspicious Activity Reports pending review
          </p>
        </div>
        <div className="flex items-center gap-2 text-sm text-gray-500">
          <FileText size={16} />
          {sars.length} report{sars.length !== 1 ? "s" : ""}
        </div>
      </div>

      {loading ? (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-8 text-center text-gray-500 text-sm animate-pulse">
          Loading SAR reports...
        </div>
      ) : error ? (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700 text-sm">
          {error}
        </div>
      ) : sars.length === 0 ? (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-8 text-center text-gray-500 text-sm">
          No SAR reports found
        </div>
      ) : (
        <div className="space-y-3">
          {sars.map((sar) => (
            <div
              key={sar.id}
              className="bg-white rounded-lg shadow-sm border border-gray-200 overflow-hidden"
            >
              <div
                className="px-6 py-4 flex items-center justify-between cursor-pointer hover:bg-gray-50 transition-colors"
                onClick={() =>
                  setExpandedId(expandedId === sar.id ? null : sar.id)
                }
              >
                <div className="flex items-center gap-4">
                  <div className="p-2 rounded-lg bg-blue-50">
                    <FileText size={18} className="text-blue-600" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-gray-900">
                      SAR Report
                    </p>
                    <p className="text-xs text-gray-500 font-mono">
                      {sar.id.slice(0, 8)}...
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-4">
                  <SARStatusBadge status={sar.status} />
                  <span className="text-xs text-gray-400">
                    {new Date(sar.created_at).toLocaleDateString()}
                  </span>
                  {expandedId === sar.id ? (
                    <ChevronUp size={16} className="text-gray-400" />
                  ) : (
                    <ChevronDown size={16} className="text-gray-400" />
                  )}
                </div>
              </div>

              {expandedId === sar.id && (
                <div className="px-6 py-4 border-t border-gray-100 bg-gray-50">
                  <div className="space-y-4">
                    <div>
                      <h4 className="text-xs font-medium text-gray-500 uppercase mb-2">
                        Narrative
                      </h4>
                      <p className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed">
                        {sar.narrative}
                      </p>
                    </div>

                    {sar.risk_indicators && sar.risk_indicators.length > 0 && (
                      <div>
                        <h4 className="text-xs font-medium text-gray-500 uppercase mb-2">
                          Risk Indicators
                        </h4>
                        <ul className="list-disc list-inside text-sm text-gray-700 space-y-1">
                          {sar.risk_indicators.map((indicator, i) => (
                            <li key={i}>{String(indicator)}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <div className="flex items-center gap-4 text-xs text-gray-500">
                      <span>
                        Investigation: {sar.investigation_id.slice(0, 8)}...
                      </span>
                      {sar.reviewed_by && (
                        <span>Reviewed by: {sar.reviewed_by}</span>
                      )}
                      {sar.submitted_at && (
                        <span>
                          Submitted:{" "}
                          {new Date(sar.submitted_at).toLocaleString()}
                        </span>
                      )}
                    </div>

                    {sar.status === "draft" && (
                      <button
                        onClick={() => handleSubmit(sar)}
                        disabled={submitting === sar.id}
                        className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors"
                      >
                        <Send size={14} />
                        {submitting === sar.id ? "Submitting..." : "Submit SAR"}
                      </button>
                    )}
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
