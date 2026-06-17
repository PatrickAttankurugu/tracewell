"use client";

import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend, BarChart, Bar,
} from "recharts";
import type { Timeseries, RiskDistribution, TypologySummary, SARPipeline } from "@/types";

const RISK_COLORS: Record<string, string> = {
  low: "#22c55e",
  medium: "#eab308",
  high: "#f97316",
  critical: "#ef4444",
};

const TYPOLOGY_COLOR = "#6366f1";

function shortDate(d: string) {
  const dt = new Date(d + "T00:00:00");
  return dt.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export function ActivityTimeseries({ data }: { data: Timeseries }) {
  const chartData = data.series.map((p) => ({ ...p, label: shortDate(p.date) }));
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={chartData} margin={{ top: 5, right: 10, left: -15, bottom: 0 }}>
        <defs>
          <linearGradient id="gAlerts" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.4} />
            <stop offset="95%" stopColor="#f59e0b" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="gInv" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.4} />
            <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" className="dark:opacity-20" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#9ca3af" }} interval="preserveStartEnd" minTickGap={24} />
        <YAxis tick={{ fontSize: 11, fill: "#9ca3af" }} allowDecimals={false} />
        <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Area type="monotone" dataKey="alerts" name="Alerts" stroke="#f59e0b" fill="url(#gAlerts)" strokeWidth={2} />
        <Area type="monotone" dataKey="investigations" name="Investigations" stroke="#3b82f6" fill="url(#gInv)" strokeWidth={2} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function RiskDonut({ distribution }: { distribution: RiskDistribution }) {
  const data = [
    { name: "Low", value: distribution.low, key: "low" },
    { name: "Medium", value: distribution.medium, key: "medium" },
    { name: "High", value: distribution.high, key: "high" },
    { name: "Critical", value: distribution.critical, key: "critical" },
  ].filter((d) => d.value > 0);

  if (!data.length) return <div className="text-sm text-gray-400">No data</div>;

  return (
    <ResponsiveContainer width="100%" height={240}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" cx="50%" cy="50%"
          innerRadius={55} outerRadius={85} paddingAngle={2}>
          {data.map((d) => <Cell key={d.key} fill={RISK_COLORS[d.key]} />)}
        </Pie>
        <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function TypologyBars({ data }: { data: TypologySummary }) {
  if (!data.typologies.length) {
    return <div className="text-sm text-gray-400">No typologies detected yet</div>;
  }
  const chartData = data.typologies.map((t) => ({
    name: t.name.replace(/_/g, " "),
    count: t.count,
  }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(200, chartData.length * 42)}>
      <BarChart data={chartData} layout="vertical" margin={{ top: 5, right: 20, left: 10, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" horizontal={false} />
        <XAxis type="number" tick={{ fontSize: 11, fill: "#9ca3af" }} allowDecimals={false} />
        <YAxis type="category" dataKey="name" tick={{ fontSize: 11, fill: "#6b7280" }} width={120} />
        <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} cursor={{ fill: "#f3f4f6" }} />
        <Bar dataKey="count" fill={TYPOLOGY_COLOR} radius={[0, 4, 4, 0]} barSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}

const STAGE_COLORS: Record<string, string> = {
  draft: "#94a3b8",
  under_review: "#3b82f6",
  approved: "#8b5cf6",
  submitted: "#0ea5e9",
  filed: "#22c55e",
  rejected: "#ef4444",
};

export function SARPipelineChart({ data }: { data: SARPipeline }) {
  const chartData = data.pipeline
    .filter((s) => s.count > 0)
    .map((s) => ({ name: s.stage.replace(/_/g, " "), count: s.count, key: s.stage }));
  if (!chartData.length) return <div className="text-sm text-gray-400">No SARs yet</div>;
  return (
    <ResponsiveContainer width="100%" height={200}>
      <BarChart data={chartData} margin={{ top: 5, right: 10, left: -15, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
        <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#6b7280" }} />
        <YAxis tick={{ fontSize: 11, fill: "#9ca3af" }} allowDecimals={false} />
        <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} cursor={{ fill: "#f3f4f6" }} />
        <Bar dataKey="count" radius={[4, 4, 0, 0]} barSize={36}>
          {chartData.map((d) => <Cell key={d.key} fill={STAGE_COLORS[d.key] || "#64748b"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
