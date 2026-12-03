import React, { useState } from "react";
import { Play } from "lucide-react";
import { api } from "../api/client";
import { useTrustChainStore } from "../store/useTrustChainStore";

export const SimulatorPanel: React.FC = () => {
  const { domainPack, setReplayResult, setMetricsData, setSources, setError } = useTrustChainStore();
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const rep = await api.replay(domainPack, 50);
      setReplayResult(rep);
      const [m, s] = await Promise.all([api.calibrationMetrics(domainPack), api.sources()]);
      setMetricsData(m);
      setSources(s.sources);
    } catch (e: any) {
      setError(e?.message || "Outcome replay failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/70 p-3">
      <div>
        <div className="text-xs font-semibold text-slate-200">Closed-Loop Outcome Replay</div>
        <div className="text-[11px] text-slate-400">Replays 50 seeded outcomes updating Beta trust, T, and ACI α_t.</div>
      </div>
      <button
        disabled={busy}
        onClick={run}
        className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
      >
        <Play className="h-3.5 w-3.5" />
        {busy ? "Replaying..." : "Replay 50 Outcomes"}
      </button>
    </div>
  );
};
