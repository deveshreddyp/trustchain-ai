import { create } from "zustand";
import { HealthResponse } from "../api/client";

export type RightTab = "audit" | "uncertainty" | "outcome" | "integrity";

interface TrustChainState {
  health: HealthResponse | null;
  domainPack: string;
  activeTab: RightTab;
  loading: boolean;
  error: string | null;
  trace: Record<string, any> | null;
  graph: { nodes: any[]; edges: any[] };
  timings: Record<string, number>;
  selectedNode: any | null;
  highlightedNodeId: string | null;
  wsEvents: any[];
  outcomeResult: Record<string, any> | null;
  counterfactualResult: Record<string, any> | null;
  replayResult: Record<string, any> | null;
  metricsData: Record<string, any> | null;
  sources: any[];

  setHealth: (h: HealthResponse) => void;
  setDomainPack: (d: string) => void;
  setActiveTab: (t: RightTab) => void;
  setLoading: (l: boolean) => void;
  setError: (e: string | null) => void;
  setEvaluation: (trace: any, graph: { nodes: any[]; edges: any[] }, timings: Record<string, number>) => void;
  setSelectedNode: (n: any | null) => void;
  setHighlightedNodeId: (id: string | null) => void;
  pushWsEvent: (ev: any) => void;
  clearWsEvents: () => void;
  setOutcomeResult: (r: any) => void;
  setCounterfactualResult: (r: any) => void;
  setReplayResult: (r: any) => void;
  setMetricsData: (m: any) => void;
  setSources: (s: any[]) => void;
  resetSession: () => void;
}

export const useTrustChainStore = create<TrustChainState>((set) => ({
  health: null,
  domainPack: "b2b_credit_underwriting",
  activeTab: "audit",
  loading: false,
  error: null,
  trace: null,
  graph: { nodes: [], edges: [] },
  timings: {},
  selectedNode: null,
  highlightedNodeId: null,
  wsEvents: [],
  outcomeResult: null,
  counterfactualResult: null,
  replayResult: null,
  metricsData: null,
  sources: [],

  setHealth: (health) => set({ health }),
  setDomainPack: (domainPack) =>
    set({ domainPack, counterfactualResult: null, outcomeResult: null, highlightedNodeId: null }),
  setActiveTab: (activeTab) => set({ activeTab }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),
  setEvaluation: (trace, graph, timings) =>
    set({ trace, graph, timings, counterfactualResult: null, outcomeResult: null, highlightedNodeId: null }),
  setSelectedNode: (selectedNode) => set({ selectedNode }),
  setHighlightedNodeId: (highlightedNodeId) => set({ highlightedNodeId }),
  pushWsEvent: (ev) => set((s) => ({ wsEvents: [...s.wsEvents.slice(-100), ev] })),
  clearWsEvents: () => set({ wsEvents: [] }),
  setOutcomeResult: (outcomeResult) => set({ outcomeResult }),
  setCounterfactualResult: (counterfactualResult) => set({ counterfactualResult }),
  setReplayResult: (replayResult) => set({ replayResult }),
  setMetricsData: (metricsData) => set({ metricsData }),
  setSources: (sources) => set({ sources }),
  resetSession: () =>
    set({
      trace: null,
      graph: { nodes: [], edges: [] },
      timings: {},
      selectedNode: null,
      highlightedNodeId: null,
      outcomeResult: null,
      counterfactualResult: null,
      replayResult: null,
      metricsData: null,
      error: null,
    }),
}));
