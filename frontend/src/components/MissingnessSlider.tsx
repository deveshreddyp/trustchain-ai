import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useTrustChainStore } from "../store/useTrustChainStore";

export const MissingnessSlider: React.FC = () => {
  const { trace, counterfactualResult, setCounterfactualResult, setError } = useTrustChainStore();
  const [resolvedMap, setResolvedMap] = useState<Record<string, "VERIFIED" | "MISSING">>({});
  const [busy, setBusy] = useState(false);

  const traceId = trace?.trace_id;
  useEffect(() => {
    setResolvedMap({});
  }, [traceId]);

  const missing: any[] = trace?.["3_uncertainty"]?.missing_information || [];
  if (!trace || missing.length === 0) return null;

  const toggleField = async (fieldId: string) => {
    const nextState: "VERIFIED" | "MISSING" = resolvedMap[fieldId] === "VERIFIED" ? "MISSING" : "VERIFIED";
    const updated = { ...resolvedMap, [fieldId]: nextState };
    setResolvedMap(updated);
    setBusy(true);
    setError(null);
    try {
      const res = await api.counterfactual(trace.trace_id, updated);
      setCounterfactualResult(res);
    } catch (e: any) {
      setError(e?.message || "Counterfactual simulation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-lg border border-indigo-900/60 bg-indigo-950/20 p-3 space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-indigo-300">What-If Missingness Simulator</span>
        <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-amber-300">
          Simulation — not recorded
        </span>
      </div>

      {missing.map((m) => {
        const isVerified = resolvedMap[m.field_id] === "VERIFIED";
        return (
          <div key={m.field_id} className="flex items-center justify-between rounded bg-slate-900/80 p-2.5">
            <div className="pr-2">
              <div className="text-xs font-medium text-slate-100">{m.field_id}</div>
              <div className="text-[11px] text-slate-400">
                Flip Prob: <span className="font-mono text-amber-300">{(m.counterfactual_flip_probability * 100).toFixed(1)}%</span>
                {" · "}Optimistic: <span className="text-emerald-400">{m.optimistic_verdict}</span>
              </div>
            </div>
            <button
              disabled={busy}
              onClick={() => toggleField(m.field_id)}
              className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                isVerified
                  ? "bg-emerald-600 text-white hover:bg-emerald-500"
                  : "bg-slate-700 text-slate-200 hover:bg-slate-600"
              }`}
            >
              {isVerified ? "VERIFIED" : "MISSING"}
            </button>
          </div>
        );
      })}

      {counterfactualResult && (
        <div className="rounded border border-emerald-800/60 bg-emerald-950/30 p-2.5 text-xs">
          <div className="font-semibold text-emerald-300">
            Simulated Verdict: {counterfactualResult.verdict}
          </div>
          <div className="mt-1 font-mono text-[11px] text-slate-300">
            Simulated C = {(counterfactualResult.uncertainty.calibrated_confidence * 100).toFixed(1)}% ·
            Conformal Set = [{counterfactualResult.uncertainty.conformal_prediction_set.join(", ")}]
          </div>
        </div>
      )}
    </div>
  );
};
