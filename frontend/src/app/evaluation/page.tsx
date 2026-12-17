"use client";

import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, XCircle, ChevronRight, Wrench, Cpu, AlertTriangle, Info } from "lucide-react";
import { getEvalRun, listEvalRuns } from "@/lib/api";
import type { EvalCaseResult, EvalRun, EvalRunListItem, TraceStep } from "@/types";

const card = "bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700";

const STEP_LABELS: Record<string, string> = {
  triage: "Triage",
  research: "Research agent",
  document_analysis: "Document agent",
  regulatory: "Regulatory agent",
  network_analysis: "Network agent",
  risk_assessment: "Risk agent",
  decision: "Decision policy",
  sar_generation: "SAR agent",
  escalation: "Escalation",
  auto_close: "Auto-close",
};

function pct(v: number | null | undefined) {
  return v === null || v === undefined ? "n/a" : `${(v * 100).toFixed(1)}%`;
}

function ms(v: number | null | undefined) {
  if (v === null || v === undefined) return "n/a";
  return v >= 1000 ? `${(v / 1000).toFixed(2)} s` : `${v.toFixed(1)} ms`;
}

function usd(v: number | null | undefined) {
  return v === null || v === undefined ? "n/a" : `$${v.toFixed(4)}`;
}

function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className={`${card} p-4`}>
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">{label}</p>
      <p className="mt-1 text-2xl font-bold text-gray-900 dark:text-gray-100">{value}</p>
      {hint && <p className="text-xs text-gray-400 mt-1">{hint}</p>}
    </div>
  );
}

function Json({ value }: { value: unknown }) {
  return (
    <pre className="text-[11px] leading-snug bg-gray-50 dark:bg-slate-900 text-gray-700 dark:text-gray-300 rounded p-2 overflow-x-auto whitespace-pre-wrap break-words">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

function StepRow({ step, totalMs }: { step: TraceStep; totalMs: number }) {
  const [open, setOpen] = useState(false);
  const left = totalMs ? (step.started_ms / totalMs) * 100 : 0;
  const width = totalMs && step.latency_ms ? Math.max((step.latency_ms / totalMs) * 100, 0.8) : 0.8;
  const tokens = step.llm_calls.reduce((a, c) => a + c.input_tokens + c.output_tokens, 0);

  return (
    <div className="border-b border-gray-100 dark:border-slate-700/60">
      <button
        onClick={() => setOpen((o) => !o)}
        className="w-full text-left px-4 py-2.5 flex items-center gap-3 hover:bg-gray-50 dark:hover:bg-slate-700/40"
      >
        <ChevronRight size={14} className={`text-gray-400 transition-transform ${open ? "rotate-90" : ""}`} />
        <span className="w-36 shrink-0 text-sm font-medium text-gray-900 dark:text-gray-100">
          {STEP_LABELS[step.name] ?? step.name}
        </span>
        <div className="flex-1 h-2 bg-gray-100 dark:bg-slate-700 rounded relative">
          <div
            className={`absolute h-2 rounded ${step.error ? "bg-red-500" : step.fallback ? "bg-amber-500" : "bg-blue-500"}`}
            style={{ left: `${left}%`, width: `${width}%` }}
          />
        </div>
        <span className="w-20 text-right text-xs text-gray-500">{ms(step.latency_ms)}</span>
        <span className="w-28 text-right text-xs text-gray-500">
          {step.tool_calls.length} tools, {step.llm_calls.length} LLM
        </span>
        <span className="w-24 text-right">
          {step.error ? (
            <span className="text-xs font-medium text-red-600">error</span>
          ) : step.fallback ? (
            <span className="text-xs font-medium text-amber-600">fallback</span>
          ) : tokens ? (
            <span className="text-xs text-gray-500">{tokens} tok</span>
          ) : null}
        </span>
      </button>
      {open && (
        <div className="px-10 pb-4 space-y-3">
          {step.error && <p className="text-xs text-red-600">{step.error}</p>}
          {step.fallback && (
            <p className="text-xs text-amber-700 dark:text-amber-400">
              Deterministic fallback used: {step.fallback_reasons.join(", ")}
            </p>
          )}
          {step.llm_calls.map((c, i) => (
            <div key={`llm-${i}`} className="text-xs">
              <div className="flex items-center gap-2 text-gray-700 dark:text-gray-300">
                <Cpu size={12} />
                <span className="font-medium">{c.agent}</span>
                <span>{c.provider}/{c.model}</span>
                <span className={c.outcome === "ok" ? "text-emerald-600" : "text-red-600"}>{c.outcome}</span>
                <span>{ms(c.latency_ms)}</span>
                <span>
                  {c.input_tokens} in / {c.output_tokens} out{c.tokens_estimated ? " (est.)" : ""}
                </span>
                <span>{usd(c.cost_usd)}</span>
              </div>
              {c.error && <p className="text-red-600 mt-1">{c.error}</p>}
            </div>
          ))}
          {step.tool_calls.map((t, i) => (
            <div key={`tool-${i}`} className="text-xs space-y-1">
              <div className="flex items-center gap-2 text-gray-700 dark:text-gray-300">
                <Wrench size={12} />
                <span className="font-mono font-medium">{t.tool}</span>
                <span className={t.ok ? "text-emerald-600" : "text-red-600"}>{t.ok ? "ok" : "failed"}</span>
                <span>{ms(t.latency_ms)}</span>
              </div>
              <div className="grid md:grid-cols-2 gap-2">
                <div>
                  <p className="text-[10px] uppercase text-gray-400 mb-0.5">args</p>
                  <Json value={t.args} />
                </div>
                <div>
                  <p className="text-[10px] uppercase text-gray-400 mb-0.5">result</p>
                  <Json value={t.error ?? t.result} />
                </div>
              </div>
            </div>
          ))}
          {!step.llm_calls.length && !step.tool_calls.length && !step.error && (
            <p className="text-xs text-gray-400">No tool or LLM calls in this step.</p>
          )}
        </div>
      )}
    </div>
  );
}

function CaseDetail({ c }: { c: EvalCaseResult }) {
  const steps = c.trace.steps;
  const totalMs = c.trace.total_ms ?? Math.max(...steps.map((s) => s.ended_ms ?? 0), 1);
  return (
    <div className={`${card} overflow-hidden`}>
      <div className="px-5 py-4 border-b border-gray-200 dark:border-slate-700">
        <div className="flex items-center gap-2">
          {c.passed ? <CheckCircle2 size={16} className="text-emerald-500" /> : <XCircle size={16} className="text-red-500" />}
          <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-100">
            {c.id}: {c.title}
          </h2>
        </div>
        <p className="text-xs text-gray-500 mt-1">{c.rationale}</p>
        <div className="grid md:grid-cols-2 gap-4 mt-3 text-xs">
          <div>
            <p className="text-gray-400 uppercase text-[10px]">Expected</p>
            <p className="text-gray-800 dark:text-gray-200">
              {c.expected.disposition}
              {c.expected.acceptable.length > 1 && ` (accepts ${c.expected.acceptable.join(" or ")})`}
            </p>
            {c.expected.required_findings.length > 0 && (
              <p className="text-gray-500">requires: {c.expected.required_findings.join(", ")}</p>
            )}
            {c.expected.forbidden_findings.length > 0 && (
              <p className="text-gray-500">forbids: {c.expected.forbidden_findings.join(", ")}</p>
            )}
          </div>
          <div>
            <p className="text-gray-400 uppercase text-[10px]">Actual</p>
            <p className="text-gray-800 dark:text-gray-200">
              {c.actual.disposition}, risk score {c.actual.risk_score ?? "n/a"}
            </p>
            <p className="text-gray-500">findings: {c.actual.findings.join(", ") || "none"}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 mt-3">
          {c.checks.map((k) => (
            <span
              key={k.name}
              title={k.detail}
              className={`text-[11px] px-2 py-0.5 rounded-full ${
                k.ok
                  ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300"
                  : "bg-red-50 text-red-700 dark:bg-red-900/30 dark:text-red-300"
              }`}
            >
              {k.name}: {k.ok ? "ok" : k.detail}
            </span>
          ))}
        </div>
      </div>
      <div className="px-4 py-2 text-[11px] text-gray-400 flex justify-between border-b border-gray-100 dark:border-slate-700">
        <span>Trace {c.trace.run_id}: steps by start time (parallel agents overlap)</span>
        <span>
          total {ms(c.trace.total_ms)}, {c.metrics.llm_calls} LLM calls, {usd(c.metrics.cost_usd)}
        </span>
      </div>
      {steps.map((s) => (
        <StepRow key={s.name} step={s} totalMs={totalMs} />
      ))}
      {c.actual.sar_narrative && (
        <div className="px-5 py-4 border-t border-gray-200 dark:border-slate-700">
          <p className="text-[10px] uppercase text-gray-400 mb-1">SAR draft narrative (synthetic case)</p>
          <p className="text-xs text-gray-700 dark:text-gray-300 whitespace-pre-wrap">{c.actual.sar_narrative}</p>
        </div>
      )}
    </div>
  );
}

export default function EvaluationPage() {
  const [runs, setRuns] = useState<EvalRunListItem[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [run, setRun] = useState<EvalRun | null>(null);
  const [caseId, setCaseId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listEvalRuns()
      .then((r) => {
        setRuns(r.runs);
        const preferred =
          r.runs.find((x) => x.name === "anthropic") ?? r.runs.find((x) => x.name === "fallback") ?? r.runs[0];
        if (preferred) setSelected(preferred.name);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load runs"));
  }, []);

  useEffect(() => {
    if (!selected) return;
    getEvalRun(selected)
      .then((r) => {
        setRun(r);
        setCaseId((prev) => (prev && r.cases.some((c) => c.id === prev) ? prev : r.cases[0]?.id ?? null));
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load run"));
  }, [selected]);

  const current = useMemo(() => run?.cases.find((c) => c.id === caseId) ?? null, [run, caseId]);

  if (error) return <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700 text-sm">{error}</div>;
  if (!run) return <div className="text-sm text-gray-400 animate-pulse">Loading eval runs...</div>;

  const s = run.summary;
  const typologies = Object.entries(s.typology_detection).filter(([, m]) => m.support > 0 || m.fp > 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">Agent Eval</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-3xl">
            The full agent graph run on {s.cases} synthetic cases written separately from the demo seeder.
            Each case has an expected disposition, required and forbidden findings, and required tool calls.
            {run.run.case_set_note ? ` ${run.run.case_set_note}` : ""}
          </p>
        </div>
        <label className="text-xs text-gray-500">
          Run{" "}
          <select
            value={selected ?? ""}
            onChange={(e) => setSelected(e.target.value)}
            className="ml-1 text-sm border border-gray-300 dark:border-slate-600 rounded px-2 py-1 bg-white dark:bg-slate-800 text-gray-900 dark:text-gray-100"
          >
            {runs.map((r) => (
              <option key={r.name} value={r.name}>
                {r.name} ({r.run.provider}
                {r.run.model ? `, ${r.run.model}` : ""})
              </option>
            ))}
          </select>
        </label>
      </div>

      {run.run.note && (
        <div className="flex gap-2 items-start text-xs text-gray-600 dark:text-gray-300 bg-blue-50 dark:bg-slate-800 border border-blue-100 dark:border-slate-700 rounded-lg p-3">
          <Info size={14} className="mt-0.5 shrink-0 text-blue-600" />
          <span>
            {run.run.note} Commit {run.run.git_sha ?? "unknown"}, {new Date(run.run.started_at).toLocaleString()}.
          </span>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-3">
        <Metric label="Case pass rate" value={pct(s.pass_rate)} hint={`${s.passed}/${s.cases} cases`} />
        <Metric label="Disposition" value={pct(s.disposition_acceptable_rate)} hint="acceptable outcome" />
        <Metric label="SAR recall" value={pct(s.sar_recall)} hint={`false SAR ${pct(s.false_sar_rate)}`} />
        <Metric label="Finding recall" value={pct(s.required_finding_recall)} hint={`${s.forbidden_finding_violations} forbidden hits`} />
        <Metric label="Tool calls" value={pct(s.tool_call_correctness)} hint="required calls made" />
        <Metric label="Fallback rate" value={pct(s.fallback_rate)} hint="LLM steps on rules" />
        <Metric
          label="Cost / case"
          value={usd(s.mean_cost_usd)}
          hint={`${s.mean_input_tokens ?? 0} in / ${s.mean_output_tokens ?? 0} out${s.tokens_estimated ? " (est.)" : ""}`}
        />
        <Metric label="Latency / case" value={ms(s.mean_latency_ms)} hint={`p95 ${ms(s.p95_latency_ms)}`} />
      </div>

      <div className="grid lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] gap-6 items-start">
        <div className={`${card} overflow-hidden`}>
          <div className="px-4 py-3 border-b border-gray-200 dark:border-slate-700 text-sm font-semibold text-gray-900 dark:text-gray-100">
            Cases
          </div>
          <div className="divide-y divide-gray-100 dark:divide-slate-700/60">
            {run.cases.map((c) => (
              <button
                key={c.id}
                onClick={() => setCaseId(c.id)}
                className={`w-full text-left px-4 py-2.5 flex items-start gap-2 text-sm hover:bg-gray-50 dark:hover:bg-slate-700/40 ${
                  c.id === caseId ? "bg-blue-50 dark:bg-slate-700/60" : ""
                }`}
              >
                {c.passed ? (
                  <CheckCircle2 size={15} className="text-emerald-500 mt-0.5 shrink-0" />
                ) : (
                  <XCircle size={15} className="text-red-500 mt-0.5 shrink-0" />
                )}
                <span className="flex-1 min-w-0">
                  <span className="block text-gray-900 dark:text-gray-100 truncate">
                    {c.id} {c.title}
                  </span>
                  <span className="block text-[11px] text-gray-500">
                    expected {c.expected.disposition}, got {c.actual.disposition}
                    {c.metrics.fallback_steps > 0 && `, ${c.metrics.fallback_steps} fallback`}
                  </span>
                </span>
              </button>
            ))}
          </div>
        </div>
        {current && <CaseDetail c={current} />}
      </div>

      {typologies.length > 0 && (
        <div className={`${card} overflow-hidden`}>
          <div className="px-5 py-3 border-b border-gray-200 dark:border-slate-700 flex items-center gap-2">
            <AlertTriangle size={14} className="text-amber-600" />
            <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-100">Typology detector on these cases</h2>
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b border-gray-100 dark:border-slate-700">
                <th className="px-5 py-2 font-medium">Typology</th>
                <th className="px-3 py-2 font-medium">Precision</th>
                <th className="px-3 py-2 font-medium">Recall</th>
                <th className="px-3 py-2 font-medium text-center">TP</th>
                <th className="px-3 py-2 font-medium text-center">FP</th>
                <th className="px-3 py-2 font-medium text-center">FN</th>
              </tr>
            </thead>
            <tbody>
              {typologies.map(([name, m]) => (
                <tr key={name} className="border-b border-gray-50 dark:border-slate-700/50 text-gray-800 dark:text-gray-200">
                  <td className="px-5 py-2 capitalize">{name.replace(/_/g, " ")}</td>
                  <td className="px-3 py-2">{pct(m.precision)}</td>
                  <td className="px-3 py-2">{pct(m.recall)}</td>
                  <td className="px-3 py-2 text-center">{m.tp}</td>
                  <td className="px-3 py-2 text-center">{m.fp}</td>
                  <td className="px-3 py-2 text-center">{m.fn}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="px-5 py-2 text-[11px] text-gray-400">
            A false positive here counts any typology the detector reported that the case did not require. Some are
            reasonable (velocity on a structuring case); others are real errors (layering on a normal importer).
          </p>
        </div>
      )}
    </div>
  );
}
