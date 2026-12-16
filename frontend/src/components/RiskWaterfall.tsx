"use client";

type RiskFactor = {
  factor?: string;
  weight?: number;
  evidence?: string;
  category?: string;
  severity?: string;
};

const CATEGORY_COLOR: Record<string, string> = {
  watchlist: "bg-red-500",
  network_analysis: "bg-purple-500",
  document: "bg-amber-500",
  regulatory: "bg-blue-500",
  alert: "bg-slate-400",
};

/**
 * Explainability waterfall: shows how each weighted risk factor accumulates into the
 * final score, so a reviewer (or auditor) can see exactly why a case scored as it did.
 */
export default function RiskWaterfall({
  factors,
  finalScore,
}: {
  factors: RiskFactor[];
  finalScore: number | null;
}) {
  if (!factors.length) {
    return <p className="text-sm text-gray-400">No contributing factors recorded.</p>;
  }

  const sorted = [...factors].sort((a, b) => (b.weight || 0) - (a.weight || 0));
  const max = finalScore && finalScore > 0 ? finalScore : Math.max(...sorted.map((f) => f.weight || 0), 1);
  let cumulative = 0;

  return (
    <div className="space-y-3">
      {sorted.map((f, i) => {
        const w = f.weight || 0;
        const start = cumulative;
        cumulative += w;
        const color = CATEGORY_COLOR[f.category || ""] || "bg-gray-400";
        return (
          <div key={i}>
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="font-medium text-gray-700 dark:text-gray-300">{f.factor}</span>
              <span className="font-semibold text-gray-900 dark:text-gray-100">+{w}</span>
            </div>
            {/* Floating segment positioned at the running total (true waterfall) */}
            <div className="relative h-3 bg-gray-100 dark:bg-slate-700 rounded-full overflow-hidden">
              <div
                className={`absolute h-full ${color} rounded-full`}
                style={{ left: `${(start / max) * 100}%`, width: `${(w / max) * 100}%` }}
              />
            </div>
            {f.evidence && (
              <p className="text-[11px] text-gray-500 mt-1">{f.evidence}</p>
            )}
          </div>
        );
      })}
      <div className="flex items-center justify-between pt-2 border-t border-gray-200 dark:border-slate-700">
        <span className="text-sm font-semibold text-gray-900 dark:text-gray-100">Final Risk Score</span>
        <span className="text-sm font-bold text-gray-900 dark:text-gray-100">{finalScore ?? "n/a"}/100</span>
      </div>
      <div className="flex flex-wrap gap-3 pt-1">
        {Object.entries(CATEGORY_COLOR).map(([cat, color]) => (
          <span key={cat} className="flex items-center gap-1 text-[10px] text-gray-500">
            <span className={`w-2.5 h-2.5 rounded-full ${color}`} /> {cat.replace(/_/g, " ")}
          </span>
        ))}
      </div>
    </div>
  );
}
