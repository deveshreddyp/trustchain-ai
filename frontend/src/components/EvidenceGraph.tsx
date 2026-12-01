import React, { useMemo } from "react";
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

const TYPE_STYLES: Record<string, { bg: string; border: string; badge: string }> = {
  source: { bg: "#0f172a", border: "#38bdf8", badge: "SOURCE" },
  evidence: { bg: "#111827", border: "#818cf8", badge: "EVIDENCE" },
  reasoning: { bg: "#1e1b4b", border: "#a78bfa", badge: "REASONING" },
  policy: { bg: "#1c1917", border: "#f59e0b", badge: "POLICY" },
  decision: { bg: "#064e3b", border: "#10b981", badge: "DECISION" },
};

export const EvidenceGraph: React.FC = () => {
  const { graph, selectedNode, setSelectedNode, highlightedNodeId } = useTrustChainStore();

  const styledNodes: Node[] = useMemo(() => {
    return (graph.nodes || []).map((n: any) => {
      const st = TYPE_STYLES[n.type] || TYPE_STYLES.evidence;
      const isHighlighted = highlightedNodeId === n.id;
      const isVeto = n.type === "policy" && n.data?.status === "HARD_VETO";
      const isBlockedDecision = n.type === "decision" && n.data?.autonomous_approval_blocked;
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
          boxShadow: isHighlighted ? "0 0 18px rgba(239,68,68,0.85)" : undefined,
        },
      };
    });
  }, [graph.nodes, highlightedNodeId]);

  const styledEdges: Edge[] = useMemo(() => {
    return (graph.edges || []).map((e: any) => {
      const isConflict = e.data?.edge_type === "CONFLICTS_WITH";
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
        },
      };
    });
  }, [graph.edges]);

  return (
    <div className="relative h-full w-full bg-[#090d16]">
      <ReactFlow
        nodes={styledNodes}
        edges={styledEdges}
        fitView
        onNodeClick={(_, node) => setSelectedNode(node)}
      >
        <Background color="#1e293b" gap={20} />
        <Controls />
        <MiniMap nodeColor="#334155" maskColor="rgba(10,14,23,0.75)" />
      </ReactFlow>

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
