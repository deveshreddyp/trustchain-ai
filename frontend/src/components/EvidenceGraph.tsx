import React, { useEffect, useMemo, useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useTrustChainStore } from "../store/useTrustChainStore";

const TYPE_STYLES: Record<string, { bg: string; border: string; badge: string; dot: string }> = {
  source: { bg: "#0f172a", border: "#38bdf8", badge: "SOURCE", dot: "#38bdf8" },
  evidence: { bg: "#111827", border: "#818cf8", badge: "EVIDENCE", dot: "#818cf8" },
  reasoning: { bg: "#1e1b4b", border: "#a78bfa", badge: "REASONING", dot: "#a78bfa" },
  policy: { bg: "#1c1917", border: "#f59e0b", badge: "POLICY", dot: "#f59e0b" },
  decision: { bg: "#064e3b", border: "#10b981", badge: "DECISION", dot: "#10b981" },
};

const STAGE_ORDER: Record<string, number> = {
  source: 1,
  evidence: 2,
  reasoning: 3,
  policy: 4,
  decision: 5,
};

export const EvidenceGraph: React.FC = () => {
  const { trace, graph, selectedNode, setSelectedNode, highlightedNodeId } = useTrustChainStore();
  const [revealStage, setRevealStage] = useState(5);

  const traceKey = trace?.trace_id || "";
  const nodeCount = graph.nodes?.length || 0;

  useEffect(() => {
    if (nodeCount === 0) {
      setRevealStage(0);
      return;
    }
    setRevealStage(1);
    const timer = window.setInterval(() => {
      setRevealStage((prev) => {
        if (prev >= 5) {
          window.clearInterval(timer);
          return 5;
        }
        return prev + 1;
      });
    }, 120);
    return () => window.clearInterval(timer);
  }, [traceKey, nodeCount]);

  const nodeStageMap = useMemo(() => {
    const map: Record<string, number> = {};
    for (const n of graph.nodes || []) {
      map[n.id] = STAGE_ORDER[n.type] ?? 2;
    }
    return map;
  }, [graph.nodes]);

  const styledNodes: Node[] = useMemo(() => {
    return (graph.nodes || []).map((n: any) => {
      const st = TYPE_STYLES[n.type] || TYPE_STYLES.evidence;
      const isHighlighted = highlightedNodeId === n.id;
      const isVeto = n.type === "policy" && n.data?.status === "HARD_VETO";
      const isBlockedDecision = n.type === "decision" && n.data?.autonomous_approval_blocked;
      const stageIdx = STAGE_ORDER[n.type] ?? 2;
      const visible = stageIdx <= revealStage;
      return {
        id: n.id,
        position: n.position,
        data: {
          ...n.data,
          label: (
            <div className="text-left">
              <div className="text-[10px] font-semibold uppercase tracking-wider opacity-75">
                {st.badge}
              </div>
              <div className="text-xs font-medium text-slate-100 truncate max-w-[180px]">
                {n.data?.label || n.id}
              </div>
            </div>
          ),
        },
        style: {
          background: isVeto ? "#450a0a" : isBlockedDecision ? "#451a03" : st.bg,
          color: "#f8fafc",
          border: `2px solid ${isHighlighted ? "#ef4444" : isVeto ? "#ef4444" : st.border}`,
          borderRadius: 10,
          padding: 8,
          width: 210,
          opacity: visible ? 1 : 0,
          transform: visible ? "translateY(0px)" : "translateY(6px)",
          transition: "opacity 220ms ease, transform 220ms ease",
          boxShadow: isHighlighted ? "0 0 18px rgba(239,68,68,0.85)" : undefined,
        },
      };
    });
  }, [graph.nodes, highlightedNodeId, revealStage]);

  const styledEdges: Edge[] = useMemo(() => {
    return (graph.edges || []).map((e: any) => {
      const isConflict = e.data?.edge_type === "CONFLICTS_WITH";
      const srcStage = nodeStageMap[e.source] ?? 1;
      const tgtStage = nodeStageMap[e.target] ?? 1;
      const visible = Math.max(srcStage, tgtStage) <= revealStage;
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        animated: isConflict,
        label: e.label,
        labelStyle: { fill: isConflict ? "#fca5a5" : "#94a3b8", fontSize: 10, fontWeight: 600 },
        labelBgStyle: { fill: "#0f172a", fillOpacity: 0.9 },
        style: {
          stroke: isConflict ? "#ef4444" : "#475569",
          strokeWidth: isConflict ? 3 : 1.5,
          opacity: visible ? 1 : 0,
          transition: "opacity 220ms ease",
        },
      };
    });
  }, [graph.edges, nodeStageMap, revealStage]);

  return (
    <div className="relative h-full w-full bg-[#090d16]">
      <ReactFlow
        nodes={styledNodes}
        edges={styledEdges}
        fitView
        onNodeClick={(_, node) => setSelectedNode(node)}
      >
        <Background color="#1e293b" gap={20} />
        <Controls position="top-left" />
        <MiniMap nodeColor="#334155" maskColor="rgba(10,14,23,0.75)" />
      </ReactFlow>

      {nodeCount === 0 && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-6">
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 px-5 py-3 text-center text-xs text-slate-300 shadow-lg backdrop-blur">
            Click <span className="font-semibold text-indigo-400">Run Decision</span>,{" "}
            <span className="font-semibold text-rose-300">Inject Adversarial Conflict</span>, or{" "}
            <span className="font-semibold text-indigo-300">Custom Case</span> to inspect the PROV-DM provenance graph.
          </div>
        </div>
      )}

      {/* Bottom-left compact PROV-DM legend pill */}
      <div className="pointer-events-none absolute bottom-4 left-4 z-10 flex flex-wrap items-center gap-3 rounded-full border border-slate-700/80 bg-slate-900/90 px-3.5 py-1.5 text-[10px] font-medium text-slate-200 shadow-lg backdrop-blur">
        {(["source", "evidence", "reasoning", "policy", "decision"] as const).map((k) => (
          <span key={k} className="flex items-center gap-1.5">
            <span
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: TYPE_STYLES[k].dot }}
            />
            {TYPE_STYLES[k].badge}
          </span>
        ))}
        <span className="flex items-center gap-1.5 border-l border-slate-700 pl-2.5 text-rose-300">
          <span className="inline-block h-0.5 w-4 animate-pulse border-t-2 border-dashed border-rose-500" />
          CONFLICTS_WITH
        </span>
      </div>

      {selectedNode && (
        <div className="absolute right-4 top-4 z-20 w-80 rounded-xl border border-slate-700 bg-slate-900/95 p-4 shadow-2xl backdrop-blur">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="text-xs font-bold uppercase tracking-wider text-indigo-400">
              {selectedNode.data?.node_type || "NODE"} — {selectedNode.id}
            </span>
            <button
              onClick={() => setSelectedNode(null)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          </div>
          <div className="mt-3 space-y-2 text-xs text-slate-300">
            {selectedNode.data?.claim && (
              <div>
                <div className="text-slate-500">Claim</div>
                <div className="text-slate-100">{selectedNode.data.claim}</div>
              </div>
            )}
            {selectedNode.data?.inference && (
              <div>
                <div className="text-slate-500">Inference</div>
                <div className="text-slate-100">{selectedNode.data.inference}</div>
              </div>
            )}
            {selectedNode.data?.locator && (
              <div>
                <div className="text-slate-500">Locator</div>
                <div className="font-mono text-sky-300 break-all">{selectedNode.data.locator}</div>
              </div>
            )}
            {selectedNode.data?.document_sha256 && (
              <div>
                <div className="text-slate-500">Document SHA-256</div>
                <div className="font-mono text-emerald-300">
                  {String(selectedNode.data.document_sha256).slice(0, 20)}...
                </div>
              </div>
            )}
            {selectedNode.data?.reliability !== undefined && (
              <div className="grid grid-cols-3 gap-2 rounded bg-slate-800/70 p-2">
                <div>
                  <div className="text-[10px] text-slate-400">Reliability</div>
                  <div className="font-mono font-semibold text-white">
                    {Number(selectedNode.data.reliability).toFixed(4)}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400">Alpha</div>
                  <div className="font-mono">{selectedNode.data.alpha}</div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400">Beta</div>
                  <div className="font-mono">{selectedNode.data.beta}</div>
                </div>
              </div>
            )}
            {selectedNode.data?.shap_contribution !== undefined && selectedNode.data?.shap_contribution !== null && (
              <div>
                <div className="text-slate-500">SHAP Contribution (φ)</div>
                <div className="font-mono font-bold text-amber-300">
                  {Number(selectedNode.data.shap_contribution).toFixed(4)}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
