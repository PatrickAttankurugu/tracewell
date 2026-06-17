"use client";

import { useEffect, useRef, useState } from "react";
import { Play, Loader2, CheckCircle2, Brain, FileSearch, Scale, Network as NetworkIcon, ShieldAlert, FileText, Gavel } from "lucide-react";
import { runInvestigation, investigationSocket } from "@/lib/api";
import type { InvestigationEvent } from "@/types";
import { toast } from "sonner";

// The agents in pipeline order, with the icon used to represent each in the theater.
const PIPELINE = [
  { key: "triage", label: "Triage", icon: FileSearch },
  { key: "research", label: "Research Agent", icon: Brain },
  { key: "document_analysis", label: "Document Agent", icon: FileText },
  { key: "regulatory", label: "Regulatory Agent", icon: Scale },
  { key: "network_analysis", label: "Network Analysis", icon: NetworkIcon },
  { key: "risk_assessment", label: "Risk Assessment", icon: ShieldAlert },
  { key: "decision", label: "Decision Engine", icon: Gavel },
];

type AgentState = "idle" | "running" | "done";

export default function LiveInvestigationTheater({
  investigationId,
  onComplete,
}: {
  investigationId: string;
  onComplete?: () => void;
}) {
  const [running, setRunning] = useState(false);
  const [states, setStates] = useState<Record<string, AgentState>>({});
  const [events, setEvents] = useState<InvestigationEvent[]>([]);
  const [finalScore, setFinalScore] = useState<number | null>(null);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    return () => socketRef.current?.close();
  }, []);

  async function start() {
    setRunning(true);
    setStates({ triage: "running" });
    setEvents([]);
    setFinalScore(null);

    // Open the live stream BEFORE triggering the run so we don't miss early events.
    const ws = investigationSocket(investigationId);
    socketRef.current = ws;

    ws.onmessage = (msg) => {
      const evt: InvestigationEvent = JSON.parse(msg.data);
      setEvents((prev) => [...prev, evt]);

      if (evt.type === "agent_completed" && evt.agent) {
        setStates((prev) => {
          const next = { ...prev, [evt.agent as string]: "done" as AgentState };
          // Light up the next agent in the pipeline as "running".
          const idx = PIPELINE.findIndex((p) => p.key === evt.agent);
          if (idx >= 0 && idx + 1 < PIPELINE.length) {
            const nextKey = PIPELINE[idx + 1].key;
            if (next[nextKey] !== "done") next[nextKey] = "running";
          }
          return next;
        });
      }

      if (evt.type === "investigation_complete") {
        setStates((prev) => {
          const all: Record<string, AgentState> = { ...prev };
          PIPELINE.forEach((p) => { all[p.key] = "done"; });
          return all;
        });
        setFinalScore(evt.risk_score ?? null);
        setRunning(false);
        ws.close();
        if (evt.error) toast.error("Investigation failed: " + evt.error);
        else toast.success(`Investigation complete — risk ${evt.risk_score ?? "?"}/100 (${evt.risk_level ?? "?"})`);
        onComplete?.();
      }
    };

    ws.onerror = () => {
      toast.error("Live stream connection error");
      setRunning(false);
    };

    try {
      await runInvestigation(investigationId);
    } catch {
      toast.error("Failed to start investigation");
      setRunning(false);
      ws.close();
    }
  }

  return (
    <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 flex items-center gap-2">
          <Brain size={16} className="text-blue-600" />
          Live Agent Investigation
        </h3>
        <button
          onClick={start}
          disabled={running}
          className="flex items-center gap-2 px-3 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors"
        >
          {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
          {running ? "Running..." : "Run Investigation"}
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-2">
        {PIPELINE.map((agent) => {
          const state = states[agent.key] ?? "idle";
          const Icon = agent.icon;
          return (
            <div
              key={agent.key}
              className={`flex flex-col items-center gap-2 p-3 rounded-lg border text-center transition-all duration-300 ${
                state === "done"
                  ? "border-emerald-300 bg-emerald-50 dark:bg-emerald-900/20 dark:border-emerald-700"
                  : state === "running"
                  ? "border-blue-400 bg-blue-50 dark:bg-blue-900/20 dark:border-blue-600 animate-pulse"
                  : "border-gray-200 bg-gray-50 dark:bg-slate-900 dark:border-slate-700"
              }`}
            >
              <div className={`relative ${state === "running" ? "text-blue-600" : state === "done" ? "text-emerald-600" : "text-gray-400"}`}>
                {state === "done" ? <CheckCircle2 size={20} /> : state === "running" ? <Loader2 size={20} className="animate-spin" /> : <Icon size={20} />}
              </div>
              <span className="text-[11px] font-medium text-gray-600 dark:text-gray-300 leading-tight">
                {agent.label}
              </span>
            </div>
          );
        })}
      </div>

      {finalScore !== null && (
        <div className="mt-4 text-center text-sm text-gray-600 dark:text-gray-300">
          Final risk score: <span className="font-bold text-gray-900 dark:text-gray-100">{finalScore}/100</span>
        </div>
      )}

      {events.length > 0 && (
        <div className="mt-4 max-h-32 overflow-auto rounded-lg bg-slate-900 p-3 font-mono text-[11px] text-slate-300 space-y-1">
          {events.map((e, i) => (
            <div key={i}>
              <span className="text-slate-500">{new Date(e.timestamp).toLocaleTimeString()}</span>{" "}
              {e.type === "agent_completed" ? (
                <span className="text-emerald-400">✓ {e.label} completed</span>
              ) : e.type === "investigation_started" ? (
                <span className="text-blue-400">▶ Investigation started for {e.customer_name}</span>
              ) : e.type === "investigation_complete" ? (
                <span className="text-yellow-400">■ Complete — {e.decision} (risk {e.risk_score})</span>
              ) : (
                <span>{e.type}</span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
