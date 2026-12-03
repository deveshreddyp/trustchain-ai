const API_BASE = "/api/v1";

export interface HealthResponse {
  status: string;
  offline_mode: boolean;
  nli_backend: string;
  domain_packs: string[];
}

export interface EvaluateResponse {
  trace: Record<string, any>;
  graph: { nodes: any[]; edges: any[] };
  timings_ms: Record<string, number>;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API ${res.status}: ${body}`);
  }
  return res.json();
}

export const api = {
  health: () => req<HealthResponse>("/health"),
  evaluate: (domain_pack: string, inject_conflict = false, documents?: Record<string, any>[]) =>
    req<EvaluateResponse>("/decisions/evaluate", {
      method: "POST",
      body: JSON.stringify({
        domain_pack,
        case_id: domain_pack,
        inject_conflict,
        ...(documents ? { documents } : {}),
      }),
    }),
  getTrace: (traceId: string) => req<Record<string, any>>(`/decisions/${traceId}`),
  counterfactual: (traceId: string, resolve_fields: Record<string, "VERIFIED" | "MISSING">) =>
    req<Record<string, any>>(`/decisions/${traceId}/counterfactual`, {
      method: "POST",
      body: JSON.stringify({ resolve_fields }),
    }),
  recordOutcome: (
    traceId: string,
    payload: {
      ground_truth_label: 0 | 1;
      actual_outcome: string;
      verified_sources?: Record<string, boolean>;
    }
  ) =>
    req<Record<string, any>>(`/decisions/${traceId}/outcome`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyTrace: (traceId: string, trace_json: Record<string, any>) =>
    req<Record<string, any>>(`/decisions/${traceId}/verify`, {
      method: "POST",
      body: JSON.stringify({ trace_json }),
    }),
  verifyChain: () => req<{ valid: boolean; first_broken_seq: number | null; total_records: number }>("/ledger/verify-chain"),
  calibrationMetrics: (domain?: string) =>
    req<Record<string, any>>(
      domain ? `/calibration/metrics?domain=${encodeURIComponent(domain)}` : "/calibration/metrics"
    ),
  sources: () => req<{ sources: any[] }>("/sources"),
  replay: (domain: string, n = 50) =>
    req<Record<string, any>>("/simulator/replay", {
      method: "POST",
      body: JSON.stringify({ domain, n }),
    }),
  resetDemo: () => req<Record<string, any>>("/demo/reset", { method: "POST" }),
};
