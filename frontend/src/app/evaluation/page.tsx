"use client";

import { useEffect, useState } from "react";
import { Gauge, Target, CheckCircle2, XCircle } from "lucide-react";
import { getTypologyEval } from "@/lib/api";
import type { EvaluationResult } from "@/types";

function MetricCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">{label}</p>
      <p className="mt-2 text-3xl font-bold text-gray-900 dark:text-gray-100">{value}</p>
      {hint && <p className="text-xs text-gray-400 mt-1">{hint}</p>}
    </div>
  );
}

function bar(value: number) {
  const pct = Math.round(value * 100);
  const color = value >= 0.8 ? "bg-emerald-500" : value >= 0.5 ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-2 bg-gray-100 dark:bg-slate-700 rounded-full overflow-hidden">
        <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs font-medium text-gray-600 dark:text-gray-300 w-9 text-right">{pct}%</span>
    </div>
  );
}

export default function EvaluationPage() {
  const [data, setData] = useState<EvaluationResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getTypologyEval()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="text-sm text-gray-400 animate-pulse">Evaluating detection engine...</div>;
  if (error) return <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700 text-sm">{error}</div>;
  if (!data) return null;

  const classes = Object.entries(data.per_class).filter(([, m]) => m.support > 0 || m.fp > 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">Model Evaluation</h1>
        <p className="text-sm text-gray-500 mt-1">
          Measured quality of the typology-detection engine against {data.cases_evaluated} labeled ground-truth cases.
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <MetricCard label="Macro F1" value={data.macro.f1.toFixed(2)} hint="unweighted across classes" />
        <MetricCard label="Macro Precision" value={data.macro.precision.toFixed(2)} />
        <MetricCard label="Macro Recall" value={data.macro.recall.toFixed(2)} />
        <MetricCard label="Cases" value={String(data.cases_evaluated)} hint="labeled scenarios" />
      </div>

      {/* Per-class metrics */}
      <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-200 dark:border-slate-700 flex items-center gap-2">
          <Target size={16} className="text-blue-600" />
          <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-100">Per-Typology Performance</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b border-gray-100 dark:border-slate-700">
                <th className="px-6 py-3 font-medium">Typology</th>
                <th className="px-4 py-3 font-medium">Precision</th>
                <th className="px-4 py-3 font-medium">Recall</th>
                <th className="px-4 py-3 font-medium">F1</th>
                <th className="px-4 py-3 font-medium text-center">TP</th>
                <th className="px-4 py-3 font-medium text-center">FP</th>
                <th className="px-4 py-3 font-medium text-center">FN</th>
                <th className="px-4 py-3 font-medium text-center">Support</th>
              </tr>
            </thead>
            <tbody>
              {classes.map(([name, m]) => (
                <tr key={name} className="border-b border-gray-50 dark:border-slate-700/50">
                  <td className="px-6 py-3 font-medium text-gray-900 dark:text-gray-200 capitalize">{name.replace(/_/g, " ")}</td>
                  <td className="px-4 py-3 w-32">{bar(m.precision)}</td>
                  <td className="px-4 py-3 w-32">{bar(m.recall)}</td>
                  <td className="px-4 py-3 font-semibold text-gray-900 dark:text-gray-100">{m.f1.toFixed(2)}</td>
                  <td className="px-4 py-3 text-center text-emerald-600">{m.tp}</td>
                  <td className="px-4 py-3 text-center text-amber-600">{m.fp}</td>
                  <td className="px-4 py-3 text-center text-red-600">{m.fn}</td>
                  <td className="px-4 py-3 text-center text-gray-500">{m.support}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Per-case ground truth vs prediction */}
      <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-200 dark:border-slate-700 flex items-center gap-2">
          <Gauge size={16} className="text-purple-600" />
          <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-100">Ground Truth vs Prediction</h2>
        </div>
        <div className="divide-y divide-gray-50 dark:divide-slate-700/50">
          {data.case_results.map((c) => (
            <div key={c.customer_id} className="px-6 py-3 flex items-center justify-between text-sm">
              <div className="flex items-center gap-3">
                {c.caught ? <CheckCircle2 size={16} className="text-emerald-500" /> : <XCircle size={16} className="text-red-500" />}
                <div>
                  <span className="text-gray-500 text-xs">expected: </span>
                  <span className="text-gray-900 dark:text-gray-200">{c.expected.length ? c.expected.join(", ").replace(/_/g, " ") : "none (clean)"}</span>
                </div>
              </div>
              <div className="text-xs text-gray-500">
                detected: {c.predicted.length ? c.predicted.join(", ").replace(/_/g, " ") : "none"}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
