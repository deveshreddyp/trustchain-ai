import React, { useState } from "react";
import { ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import { useTrustChainStore } from "../store/useTrustChainStore";

export const ConflictInjectorButton: React.FC = () => {
  const { domainPack, setEvaluation, setError } = useTrustChainStore();
  const [busy, setBusy] = useState(false);
  const [lastLatency, setLastLatency] = useState<number | null>(null);

  const inject = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.evaluate(domainPack, true);
      setEvaluation(res.trace, res.graph, res.timings_ms);
      setLastLatency(res.timings_ms.total_ms ?? null);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <button
      disabled={busy}
      onClick={inject}
      className="flex items-center gap-1.5 rounded-lg border border-rose-700 bg-rose-950/70 px-3 py-1.5 text-xs font-semibold text-rose-200 hover:bg-rose-900/80 disabled:opacity-50"
    >
      <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />
      {busy ? "Injecting..." : "Inject Adversarial Conflict"}
      {lastLatency !== null && <span className="font-mono text-[10px] text-rose-300">({lastLatency}ms)</span>}
    </button>
  );
};
