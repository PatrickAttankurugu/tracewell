"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Search,
  CheckCircle,
  FileText,
  Activity,
  TrendingUp,
  Network,
  Shield,
  Database,
  Zap,
} from "lucide-react";
import {
  getStats,
  getRecentActivity,
  getRiskDistribution,
  getTypologySummary,
  getVolumeStats,
  seedDatabase,
} from "@/lib/api";
import type {
  DashboardStats,
  AuditLog,
  RiskDistribution,
  TypologySummary,
  VolumeStats,
} from "@/types";

function StatCard({
  label,
  value,
  icon: Icon,
  color,
}: {
  label: string;
  value: string | number;
  icon: React.ComponentType<{ size?: number; className?: string }>;
  color: string;
}) {
  const colorMap: Record<string, string> = {
    blue: "bg-blue-50 text-blue-600",
    amber: "bg-amber-50 text-amber-600",
    green: "bg-green-50 text-green-600",
    red: "bg-red-50 text-red-600",
    purple: "bg-purple-50 text-purple-600",
    slate: "bg-slate-50 text-slate-600",
  };

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">
            {label}
          </p>
          <p className="mt-2 text-2xl font-bold text-gray-900">{value}</p>
        </div>
        <div className={`p-3 rounded-lg ${colorMap[color] || colorMap.blue}`}>
          <Icon size={20} />
        </div>
      </div>
    </div>
  );
}

function RiskBar({
  distribution,
}: {
  distribution: RiskDistribution;
}) {
  const total =
    distribution.low +
    distribution.medium +
    distribution.high +
    distribution.critical;
  if (total === 0) return <div className="text-sm text-gray-400">No data</div>;

  const segments = [
    { label: "Low", count: distribution.low, color: "bg-green-500" },
    { label: "Medium", count: distribution.medium, color: "bg-yellow-500" },
    { label: "High", count: distribution.high, color: "bg-orange-500" },
    { label: "Critical", count: distribution.critical, color: "bg-red-500" },
  ];

  return (
    <div className="space-y-3">
      <div className="flex h-4 rounded-full overflow-hidden bg-gray-100">
        {segments.map(
          (seg) =>
            seg.count > 0 && (
              <div
                key={seg.label}
                className={`${seg.color} transition-all`}
                style={{ width: `${(seg.count / total) * 100}%` }}
              />
            )
        )}
      </div>
      <div className="grid grid-cols-4 gap-2">
        {segments.map((seg) => (
          <div key={seg.label} className="text-center">
            <div className="flex items-center justify-center gap-1.5">
              <div className={`w-2.5 h-2.5 rounded-full ${seg.color}`} />
              <span className="text-xs text-gray-500">{seg.label}</span>
            </div>
            <p className="text-sm font-bold text-gray-900 mt-0.5">
              {seg.count}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}

function TypologyChart({ data }: { data: TypologySummary }) {
  if (!data.typologies.length) {
    return <div className="text-sm text-gray-400">No typologies detected yet</div>;
  }

  const max = Math.max(...data.typologies.map((t) => t.count));
  const colorMap: Record<string, string> = {
    structuring: "bg-orange-500",
    layering: "bg-red-500",
    round_tripping: "bg-purple-500",
    rapid_movement: "bg-blue-500",
    velocity_anomaly: "bg-yellow-500",
    high_risk_jurisdiction: "bg-rose-500",
  };

  return (
    <div className="space-y-2.5">
      {data.typologies.map((t) => (
        <div key={t.name} className="space-y-1">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-gray-700 capitalize">
              {t.name.replace(/_/g, " ")}
            </span>
            <span className="text-gray-500">{t.count}</span>
          </div>
          <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full ${colorMap[t.name] || "bg-slate-500"}`}
              style={{ width: `${(t.count / max) * 100}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function formatTimestamp(ts: string) {
  const d = new Date(ts);
  return d.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatVolume(v: number): string {
  if (v >= 1_000_000_000) return `${(v / 1_000_000_000).toFixed(1)}B`;
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
  if (v >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return v.toFixed(0);
}

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [activity, setActivity] = useState<AuditLog[]>([]);
  const [riskDist, setRiskDist] = useState<RiskDistribution | null>(null);
  const [typologies, setTypologies] = useState<TypologySummary | null>(null);
  const [volumeStats, setVolumeStats] = useState<VolumeStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      const [s, a, rd, ts, vs] = await Promise.all([
        getStats(),
        getRecentActivity(),
        getRiskDistribution(),
        getTypologySummary(),
        getVolumeStats(),
      ]);
      setStats(s);
      setActivity(a);
      setRiskDist(rd);
      setTypologies(ts);
      setVolumeStats(vs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleSeed() {
    setSeeding(true);
    try {
      await seedDatabase();
      setLoading(true);
      await load();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Seeding failed");
    } finally {
      setSeeding(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <div
              key={i}
              className="bg-white rounded-lg shadow-sm border border-gray-200 p-6 animate-pulse"
            >
              <div className="h-3 bg-gray-200 rounded w-1/2 mb-4" />
              <div className="h-7 bg-gray-200 rounded w-1/3" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700 text-sm">
          {error}
        </div>
      </div>
    );
  }

  const isEmpty = !stats?.total_alerts && !volumeStats?.total_transactions;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            Command Center
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Real-time compliance monitoring & investigation overview
          </p>
        </div>
        <div className="flex items-center gap-3">
          {isEmpty && (
            <button
              onClick={handleSeed}
              disabled={seeding}
              className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              <Database size={14} />
              {seeding ? "Seeding..." : "Load Demo Data"}
            </button>
          )}
          <div className="flex items-center gap-2 text-sm text-gray-500">
            <TrendingUp size={16} />
            Avg Risk:{" "}
            <span className="font-semibold text-gray-900">
              {stats?.average_risk_score?.toFixed(1) ?? "N/A"}
            </span>
          </div>
        </div>
      </div>

      {/* Top-level stats */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <StatCard
          label="Alerts"
          value={stats?.total_alerts ?? 0}
          icon={AlertTriangle}
          color="amber"
        />
        <StatCard
          label="Active"
          value={stats?.pending_investigations ?? 0}
          icon={Search}
          color="blue"
        />
        <StatCard
          label="Completed"
          value={stats?.completed_investigations ?? 0}
          icon={CheckCircle}
          color="green"
        />
        <StatCard
          label="Escalated"
          value={stats?.escalated_cases ?? 0}
          icon={Shield}
          color="red"
        />
        <StatCard
          label="SARs"
          value={stats?.sar_reports_filed ?? 0}
          icon={FileText}
          color="purple"
        />
        <StatCard
          label="Transactions"
          value={volumeStats ? formatVolume(volumeStats.total_transactions) : "0"}
          icon={Zap}
          color="slate"
        />
      </div>

      {/* Volume stats bar */}
      {volumeStats && volumeStats.total_transactions > 0 && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-gray-900">
              Transaction Overview
            </h3>
            <span className="text-xs text-gray-500">
              {volumeStats.total_customers} customers monitored
            </span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-center">
            <div>
              <p className="text-xs text-gray-500">Total Volume</p>
              <p className="text-lg font-bold text-gray-900">
                NGN {formatVolume(volumeStats.total_volume)}
              </p>
            </div>
            <div>
              <p className="text-xs text-gray-500">Total Transactions</p>
              <p className="text-lg font-bold text-gray-900">
                {volumeStats.total_transactions}
              </p>
            </div>
            <div>
              <p className="text-xs text-gray-500">Flagged</p>
              <p className="text-lg font-bold text-red-600">
                {volumeStats.flagged_transactions}
              </p>
            </div>
            <div>
              <p className="text-xs text-gray-500">Flag Rate</p>
              <p className="text-lg font-bold text-amber-600">
                {volumeStats.flagged_percentage}%
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Middle section: Risk distribution + Typologies */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Shield size={16} className="text-blue-600" />
            Risk Distribution
          </h3>
          {riskDist ? (
            <RiskBar distribution={riskDist} />
          ) : (
            <div className="text-sm text-gray-400">No data</div>
          )}
        </div>

        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Network size={16} className="text-purple-600" />
            Typologies Detected
            {typologies && typologies.total_detected > 0 && (
              <span className="ml-auto text-xs px-2 py-0.5 rounded-full bg-purple-100 text-purple-700">
                {typologies.total_detected} total
              </span>
            )}
          </h3>
          {typologies ? (
            <TypologyChart data={typologies} />
          ) : (
            <div className="text-sm text-gray-400">No data</div>
          )}
        </div>
      </div>

      {/* Recent activity */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200">
        <div className="px-6 py-4 border-b border-gray-200">
          <h2 className="text-sm font-semibold text-gray-900 flex items-center gap-2">
            <Activity size={16} />
            Recent Activity
          </h2>
        </div>
        <div className="divide-y divide-gray-100">
          {activity.length === 0 ? (
            <div className="px-6 py-8 text-center text-gray-500 text-sm">
              No recent activity. Click &quot;Load Demo Data&quot; to get started.
            </div>
          ) : (
            activity.slice(0, 10).map((log) => (
              <div
                key={log.id}
                className="px-6 py-3 flex items-center justify-between hover:bg-gray-50 transition-colors"
              >
                <div className="flex items-center gap-3">
                  <div className="w-7 h-7 rounded-full bg-slate-100 flex items-center justify-center text-xs font-medium text-slate-600">
                    {log.agent.charAt(0).toUpperCase()}
                  </div>
                  <div>
                    <p className="text-sm font-medium text-gray-900">
                      {log.action.replace(/_/g, " ")}
                    </p>
                    <p className="text-xs text-gray-500">by {log.agent}</p>
                  </div>
                </div>
                <span className="text-xs text-gray-400">
                  {formatTimestamp(log.timestamp)}
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
