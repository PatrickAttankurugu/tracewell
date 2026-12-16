"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import {
  Network,
  ArrowUpRight,
  ArrowDownLeft,
  Globe,
  DollarSign,
  ZoomIn,
  ZoomOut,
  Maximize2,
  X,
} from "lucide-react";
import { getCustomers, getCustomerGraph } from "@/lib/api";
import type { Customer, NetworkGraph, GraphNode, GraphEdge } from "@/types";

const HIGH_RISK_COUNTRIES = ["SY", "KP", "AF", "IR", "MM", "YE", "LY", "SO", "SD"];

function formatAmount(amount: number): string {
  if (amount >= 1_000_000_000) return `${(amount / 1_000_000_000).toFixed(1)}B`;
  if (amount >= 1_000_000) return `${(amount / 1_000_000).toFixed(1)}M`;
  if (amount >= 1_000) return `${(amount / 1_000).toFixed(1)}K`;
  return amount.toFixed(0);
}

// SVG-based force-directed graph visualization
function ForceGraph({
  nodes,
  edges,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
}) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [positions, setPositions] = useState<
    Record<string, { x: number; y: number }>
  >({});
  const [hoveredNode, setHoveredNode] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  // Pan/zoom transform applied to the graph group (viewBox coordinate space).
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const dragRef = useRef<{ x: number; y: number } | null>(null);

  const VB_W = 800;
  const VB_H = 500;

  function zoomBy(factor: number) {
    setView((v) => {
      const k = Math.max(0.4, Math.min(4, v.k * factor));
      // Keep the viewBox center fixed while scaling.
      const cx = VB_W / 2, cy = VB_H / 2;
      return {
        k,
        x: cx - (cx - v.x) * (k / v.k),
        y: cy - (cy - v.y) * (k / v.k),
      };
    });
  }

  function resetView() {
    setView({ x: 0, y: 0, k: 1 });
  }

  function onWheel(e: React.WheelEvent) {
    e.preventDefault();
    zoomBy(e.deltaY < 0 ? 1.15 : 1 / 1.15);
  }

  function onMouseDownBg(e: React.MouseEvent) {
    dragRef.current = { x: e.clientX, y: e.clientY };
  }

  function onMouseMove(e: React.MouseEvent) {
    if (!dragRef.current || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    // Convert screen-pixel deltas into viewBox units so panning tracks the cursor.
    const sx = VB_W / rect.width;
    const sy = VB_H / rect.height;
    const dx = (e.clientX - dragRef.current.x) * sx;
    const dy = (e.clientY - dragRef.current.y) * sy;
    dragRef.current = { x: e.clientX, y: e.clientY };
    setView((v) => ({ ...v, x: v.x + dx, y: v.y + dy }));
  }

  function endDrag() {
    dragRef.current = null;
  }

  useEffect(() => {
    if (nodes.length === 0) return;

    // Simple force-directed layout
    const width = 800;
    const height = 500;
    const centerX = width / 2;
    const centerY = height / 2;

    const pos: Record<string, { x: number; y: number; vx: number; vy: number }> = {};

    // Initialize positions in a circle
    nodes.forEach((node, i) => {
      if (node.type === "subject") {
        pos[node.id] = { x: centerX, y: centerY, vx: 0, vy: 0 };
      } else {
        const angle = (2 * Math.PI * i) / (nodes.length - 1);
        const radius = 180;
        pos[node.id] = {
          x: centerX + radius * Math.cos(angle),
          y: centerY + radius * Math.sin(angle),
          vx: 0,
          vy: 0,
        };
      }
    });

    // Run simulation
    for (let iter = 0; iter < 100; iter++) {
      // Repulsion between all nodes
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = pos[nodes[i].id];
          const b = pos[nodes[j].id];
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
          const force = 5000 / (dist * dist);
          const fx = (dx / dist) * force;
          const fy = (dy / dist) * force;
          a.vx -= fx;
          a.vy -= fy;
          b.vx += fx;
          b.vy += fy;
        }
      }

      // Attraction along edges
      const edgeSet = new Set<string>();
      edges.forEach((e) => {
        const key = `${e.source}-${e.target}`;
        if (edgeSet.has(key)) return;
        edgeSet.add(key);
        const a = pos[e.source];
        const b = pos[e.target];
        if (!a || !b) return;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
        const force = (dist - 150) * 0.01;
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      });

      // Center gravity
      nodes.forEach((node) => {
        const p = pos[node.id];
        p.vx += (centerX - p.x) * 0.01;
        p.vy += (centerY - p.y) * 0.01;
      });

      // Apply velocity with damping
      nodes.forEach((node) => {
        const p = pos[node.id];
        p.vx *= 0.8;
        p.vy *= 0.8;
        p.x += p.vx;
        p.y += p.vy;
        // Bounds
        p.x = Math.max(40, Math.min(width - 40, p.x));
        p.y = Math.max(40, Math.min(height - 40, p.y));
      });
    }

    const result: Record<string, { x: number; y: number }> = {};
    nodes.forEach((node) => {
      result[node.id] = { x: pos[node.id].x, y: pos[node.id].y };
    });
    setPositions(result);
  }, [nodes, edges]);

  if (nodes.length === 0) {
    return (
      <div className="flex items-center justify-center h-[500px] text-gray-400 text-sm">
        Select a customer to view their transaction network
      </div>
    );
  }

  // Aggregate edges between same pairs
  const edgeMap = new Map<string, { count: number; totalAmount: number; edge: GraphEdge }>();
  edges.forEach((e) => {
    const key = `${e.source}-${e.target}`;
    const existing = edgeMap.get(key);
    if (existing) {
      existing.count++;
      existing.totalAmount += e.amount;
    } else {
      edgeMap.set(key, { count: 1, totalAmount: e.amount, edge: e });
    }
  });

  return (
    <div className="relative">
      {/* Zoom controls */}
      <div className="absolute top-3 right-3 z-10 flex flex-col gap-1">
        <button onClick={() => zoomBy(1.15)} title="Zoom in"
          className="p-1.5 rounded-md bg-white dark:bg-slate-700 border border-gray-200 dark:border-slate-600 shadow-sm hover:bg-gray-50 dark:hover:bg-slate-600">
          <ZoomIn size={14} className="text-gray-600 dark:text-gray-200" />
        </button>
        <button onClick={() => zoomBy(1 / 1.15)} title="Zoom out"
          className="p-1.5 rounded-md bg-white dark:bg-slate-700 border border-gray-200 dark:border-slate-600 shadow-sm hover:bg-gray-50 dark:hover:bg-slate-600">
          <ZoomOut size={14} className="text-gray-600 dark:text-gray-200" />
        </button>
        <button onClick={resetView} title="Reset view"
          className="p-1.5 rounded-md bg-white dark:bg-slate-700 border border-gray-200 dark:border-slate-600 shadow-sm hover:bg-gray-50 dark:hover:bg-slate-600">
          <Maximize2 size={14} className="text-gray-600 dark:text-gray-200" />
        </button>
      </div>

      <p className="absolute top-3 left-3 z-10 text-[11px] text-gray-400 select-none">
        Scroll to zoom · drag to pan · click a node for details
      </p>

      <svg
        ref={svgRef}
        viewBox="0 0 800 500"
        className={`w-full h-[500px] ${dragRef.current ? "cursor-grabbing" : "cursor-grab"}`}
        onWheel={onWheel}
        onMouseDown={onMouseDownBg}
        onMouseMove={onMouseMove}
        onMouseUp={endDrag}
        onMouseLeave={endDrag}
      >
        <defs>
          <marker id="arrowhead" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
            <polygon points="0 0, 8 3, 0 6" fill="#94a3b8" />
          </marker>
        </defs>

        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {/* Edges */}
          {Array.from(edgeMap.values()).map(({ edge, count, totalAmount }, i) => {
            const from = positions[edge.source];
            const to = positions[edge.target];
            if (!from || !to) return null;
            const strokeWidth = Math.min(4, 1 + count * 0.5);
            const isHighlighted = hoveredNode === edge.source || hoveredNode === edge.target;
            return (
              <g key={i}>
                <line
                  x1={from.x} y1={from.y} x2={to.x} y2={to.y}
                  stroke={isHighlighted ? "#3b82f6" : "#cbd5e1"}
                  strokeWidth={strokeWidth}
                  markerEnd="url(#arrowhead)"
                  opacity={hoveredNode && !isHighlighted ? 0.15 : 0.6}
                />
                {isHighlighted && (
                  <text x={(from.x + to.x) / 2} y={(from.y + to.y) / 2 - 8}
                    textAnchor="middle" className="text-[9px] fill-blue-600 font-medium">
                    {formatAmount(totalAmount)} ({count}x)
                  </text>
                )}
              </g>
            );
          })}

          {/* Nodes */}
          {nodes.map((node) => {
            const pos = positions[node.id];
            if (!pos) return null;
            const isSubject = node.type === "subject";
            const isHighlighted = hoveredNode === node.id;
            const isSelected = selectedNode?.id === node.id;
            const radius = isSubject ? 22 : 14;
            const fill = isSubject
              ? "#2563eb"
              : node.country && HIGH_RISK_COUNTRIES.includes(node.country)
              ? "#ef4444"
              : "#64748b";

            return (
              <g
                key={node.id}
                onMouseEnter={() => setHoveredNode(node.id)}
                onMouseLeave={() => setHoveredNode(null)}
                onClick={(e) => { e.stopPropagation(); setSelectedNode(node); }}
                className="cursor-pointer"
              >
                <circle
                  cx={pos.x} cy={pos.y} r={radius} fill={fill}
                  stroke={isSelected ? "#f59e0b" : isHighlighted ? "#1d4ed8" : "white"}
                  strokeWidth={isSelected ? 4 : isHighlighted ? 3 : 2}
                  opacity={hoveredNode && !isHighlighted ? 0.4 : 1}
                />
                <text x={pos.x} y={pos.y + radius + 14} textAnchor="middle"
                  className={`text-[10px] font-medium ${isHighlighted ? "fill-blue-700" : "fill-gray-600 dark:fill-gray-300"}`}>
                  {node.label.length > 18 ? node.label.slice(0, 16) + "..." : node.label}
                </text>
                {node.country && (
                  <text x={pos.x} y={pos.y + radius + 25} textAnchor="middle" className="text-[8px] fill-gray-400">
                    {node.country}
                  </text>
                )}
                {isSubject && (
                  <text x={pos.x} y={pos.y + 4} textAnchor="middle" className="text-[10px] fill-white font-bold">S</text>
                )}
              </g>
            );
          })}
        </g>
      </svg>

      {/* Node details panel */}
      {selectedNode && (
        <div className="absolute bottom-3 left-3 z-10 w-64 bg-white dark:bg-slate-800 rounded-lg border border-gray-200 dark:border-slate-600 shadow-lg p-4">
          <div className="flex items-start justify-between mb-2">
            <div>
              <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">{selectedNode.label}</p>
              <p className="text-xs text-gray-500 capitalize">{selectedNode.type}</p>
            </div>
            <button onClick={() => setSelectedNode(null)} className="text-gray-400 hover:text-gray-600">
              <X size={14} />
            </button>
          </div>
          <dl className="space-y-1 text-xs">
            {selectedNode.country && (
              <div className="flex justify-between">
                <dt className="text-gray-500">Country</dt>
                <dd className={`font-medium ${HIGH_RISK_COUNTRIES.includes(selectedNode.country) ? "text-red-600" : "text-gray-900 dark:text-gray-200"}`}>
                  {selectedNode.country}{HIGH_RISK_COUNTRIES.includes(selectedNode.country) ? " (high-risk)" : ""}
                </dd>
              </div>
            )}
            {selectedNode.bank && (
              <div className="flex justify-between"><dt className="text-gray-500">Bank</dt><dd className="font-medium text-gray-900 dark:text-gray-200">{selectedNode.bank}</dd></div>
            )}
            {selectedNode.risk_rating && (
              <div className="flex justify-between"><dt className="text-gray-500">Risk rating</dt><dd className="font-medium text-gray-900 dark:text-gray-200 capitalize">{selectedNode.risk_rating}</dd></div>
            )}
            {typeof selectedNode.transaction_count === "number" && (
              <div className="flex justify-between"><dt className="text-gray-500">Transactions</dt><dd className="font-medium text-gray-900 dark:text-gray-200">{selectedNode.transaction_count}</dd></div>
            )}
            {typeof selectedNode.total_volume === "number" && (
              <div className="flex justify-between"><dt className="text-gray-500">Volume</dt><dd className="font-medium text-gray-900 dark:text-gray-200">{formatAmount(selectedNode.total_volume)}</dd></div>
            )}
          </dl>
        </div>
      )}
    </div>
  );
}

export default function NetworkPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedCustomer, setSelectedCustomer] = useState<string>("");
  const [graph, setGraph] = useState<NetworkGraph | null>(null);
  const [loading, setLoading] = useState(true);
  const [graphLoading, setGraphLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getCustomers()
      .then(setCustomers)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load")
      )
      .finally(() => setLoading(false));
  }, []);

  const loadGraph = useCallback(async (customerId: string) => {
    if (!customerId) return;
    setGraphLoading(true);
    setError(null);
    try {
      const data = await getCustomerGraph(customerId);
      setGraph(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load network graph"
      );
    } finally {
      setGraphLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedCustomer) loadGraph(selectedCustomer);
  }, [selectedCustomer, loadGraph]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            Transaction Network Graph
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Graph-based entity relationship and fund flow analysis
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Network size={16} className="text-blue-600" />
          <span className="text-sm text-gray-500">
            Interactive Network Visualization
          </span>
        </div>
      </div>

      {/* Customer selector */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Select Customer to Analyze
        </label>
        <select
          value={selectedCustomer}
          onChange={(e) => setSelectedCustomer(e.target.value)}
          className="w-full max-w-md rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          disabled={loading}
        >
          <option value="">Choose a customer...</option>
          {customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.customer_type}) - Risk: {c.risk_rating}
            </option>
          ))}
        </select>
      </div>

      {/* Graph visualization */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">
            {graph ? `${graph.customer_name} - Transaction Network` : "Network Visualization"}
          </h2>
          {graph && (
            <div className="flex items-center gap-4 text-xs text-gray-500">
              <span className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full bg-blue-600" /> Subject
              </span>
              <span className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full bg-slate-500" /> Counterparty
              </span>
              <span className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full bg-red-500" /> High Risk
              </span>
            </div>
          )}
        </div>

        {graphLoading ? (
          <div className="h-[500px] flex items-center justify-center">
            <div className="text-gray-400 text-sm animate-pulse">
              Loading network graph...
            </div>
          </div>
        ) : error ? (
          <div className="p-4 bg-red-50 text-red-700 text-sm">{error}</div>
        ) : (
          <ForceGraph
            nodes={graph?.nodes || []}
            edges={graph?.edges || []}
          />
        )}
      </div>

      {/* Network stats */}
      {graph && graph.stats && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
            <div className="flex items-center gap-2 mb-1">
              <DollarSign size={14} className="text-green-600" />
              <span className="text-xs font-medium text-gray-500">
                Total Volume
              </span>
            </div>
            <p className="text-lg font-bold text-gray-900">
              {formatAmount(graph.stats.total_volume)}
            </p>
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
            <div className="flex items-center gap-2 mb-1">
              <Network size={14} className="text-blue-600" />
              <span className="text-xs font-medium text-gray-500">
                Transactions
              </span>
            </div>
            <p className="text-lg font-bold text-gray-900">
              {graph.stats.total_transactions}
            </p>
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
            <div className="flex items-center gap-2 mb-1">
              <Globe size={14} className="text-purple-600" />
              <span className="text-xs font-medium text-gray-500">
                Counterparties
              </span>
            </div>
            <p className="text-lg font-bold text-gray-900">
              {graph.stats.unique_counterparties}
            </p>
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
            <div className="flex items-center gap-2 mb-1">
              <ArrowDownLeft size={14} className="text-green-600" />
              <span className="text-xs font-medium text-gray-500">
                Inbound
              </span>
            </div>
            <p className="text-lg font-bold text-gray-900">
              {formatAmount(graph.stats.inbound_volume)}
            </p>
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
            <div className="flex items-center gap-2 mb-1">
              <ArrowUpRight size={14} className="text-red-600" />
              <span className="text-xs font-medium text-gray-500">
                Outbound
              </span>
            </div>
            <p className="text-lg font-bold text-gray-900">
              {formatAmount(graph.stats.outbound_volume)}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
