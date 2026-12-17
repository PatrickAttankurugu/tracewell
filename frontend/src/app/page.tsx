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
  getTimeseries,
  getSARPipeline,
  seedDatabase,
} from "@/lib/api";
import type {
  DashboardStats,
  AuditLog,
  RiskDistribution,
  TypologySummary,
  VolumeStats,
  Timeseries,
  SARPipeline,
} from "@/types";
import { ActivityTimeseries, RiskDonut, TypologyBars, SARPipelineChart } from "@/components/Charts";
import { toast } from "sonner";
import Link from "next/link";
import { Sparkles } from "lucide-react";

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
  const [timeseries, setTimeseries] = useState<Timeseries | null>(null);
  const [sarPipeline, setSarPipeline] = useState<SARPipeline | null>(null);
  const [loading, setLoading] = useState(true);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      const [s, a, rd, ts, vs, tsr, sp] = await Promise.all([
        getStats(),
        getRecentActivity(),
        getRiskDistribution(),
        getTypologySummary(),
        getVolumeStats(),
        getTimeseries(30),
        getSARPipeline(),
      ]);
      setStats(s);
      setActivity(a);
      setRiskDist(rd);
      setTypologies(ts);
      setVolumeStats(vs);
      setTimeseries(tsr);
      setSarPipeline(sp);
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
      toast.success("Demo data loaded");
      setLoading(true);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Seeding failed");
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
            Dashboard
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Alerts, investigations and SAR drafts on the synthetic demo data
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

      {/* Guided cue: point cold visitors at the headline feature */}
      <Link
        href="/investigations"
        className="flex items-center gap-3 rounded-lg border border-blue-200 dark:border-blue-800 bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-blue-900/20 dark:to-indigo-900/20 px-4 py-3 hover:shadow-sm transition-shadow group"
      >
        <div className="p-2 rounded-lg bg-blue-600 text-white">
          <Sparkles size={16} />
        </div>
        <div className="flex-1">
          <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
            Start here: run one investigation, then read how the system scores.
          </p>
          <p className="text-xs text-gray-600 dark:text-gray-400">
            Open any investigation and press <span className="font-medium">Run Investigation</span> to watch six agents work the case step by step. The Agent Eval page shows the pass rate, the failures, and the cost per case.
          </p>
        </div>
        <span className="text-sm font-medium text-blue-600 group-hover:translate-x-0.5 transition-transform">
          Try it →
        </span>
      </Link>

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

      {/* Activity trend (30-day time series) */}
      <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
        <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-4 flex items-center gap-2">
          <Activity size={16} className="text-blue-600" />
          Alerts &amp; Investigations: 30-Day Trend
        </h3>
        {timeseries ? (
          <ActivityTimeseries data={timeseries} />
        ) : (
          <div className="text-sm text-gray-400">No data</div>
        )}
      </div>

      {/* Middle section: Risk distribution + Typologies */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-4 flex items-center gap-2">
            <Shield size={16} className="text-blue-600" />
            Risk Distribution
          </h3>
          {riskDist ? (
            <RiskDonut distribution={riskDist} />
          ) : (
            <div className="text-sm text-gray-400">No data</div>
          )}
        </div>

        <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-4 flex items-center gap-2">
            <Network size={16} className="text-purple-600" />
            Typologies Detected
            {typologies && typologies.total_detected > 0 && (
              <span className="ml-auto text-xs px-2 py-0.5 rounded-full bg-purple-100 text-purple-700">
                {typologies.total_detected} total
              </span>
            )}
          </h3>
          {typologies ? (
            <TypologyBars data={typologies} />
          ) : (
            <div className="text-sm text-gray-400">No data</div>
          )}
        </div>
      </div>

      {/* SAR pipeline */}
      {sarPipeline && sarPipeline.total > 0 && (
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow-sm border border-gray-200 dark:border-slate-700 p-5">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-4 flex items-center gap-2">
            <FileText size={16} className="text-emerald-600" />
            SAR Filing Pipeline
            <span className="ml-auto text-xs px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700">
              {sarPipeline.total} total
            </span>
          </h3>
          <SARPipelineChart data={sarPipeline} />
        </div>
      )}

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
              No recent activity yet. Run an investigation to see it here.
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
