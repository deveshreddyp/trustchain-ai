import React from "react";
import { useTrustChainStore } from "../store/useTrustChainStore";
import { ConformalSetCard } from "./ConformalSetCard";
import { MissingnessSlider } from "./MissingnessSlider";

export const UncertaintyPanel: React.FC = () => {
  const { trace } = useTrustChainStore();
  const uq = trace?.["3_uncertainty"];

  if (!uq) {
    return <div className="p-6 text-sm text-slate-400">Run a decision to inspect calibrated uncertainty.</div>;
  }

  const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

  return (
    <div className="space-y-4 p-4">
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
          <div className="text-[11px] text-slate-400">Raw Scaled Prob (p)</div>
          <div className="mt-1 font-mono text-xl font-bold text-slate-200">{pct(uq.temperature_scaled_prob)}</div>
          <div className="text-[10px] text-slate-500">T = {uq.temperature_T} · logit z = {uq.raw_logit.toFixed(3)}</div>
        </div>
        <div className="rounded-lg border border-indigo-800/70 bg-indigo-950/30 p-3">
          <div className="text-[11px] text-indigo-300">Calibrated Confidence (C)</div>
          <div className="mt-1 font-mono text-xl font-bold text-white">{pct(uq.calibrated_confidence)}</div>
          <div className="text-[10px] text-slate-400">Mean source w̄ = {uq.mean_source_reliability.toFixed(3)}</div>
        </div>
      </div>

      <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-900/70 p-3">
        <div>
          <div className="flex justify-between text-xs">
            <span className="text-rose-300">Aleatoric Conflict Penalty (P_c)</span>
            <span className="font-mono">{pct(uq.aleatoric_conflict)}</span>
          </div>
          <div className="mt-1 h-2 w-full rounded bg-slate-800">
            <div className="h-2 rounded bg-rose-500" style={{ width: `${Math.min(100, uq.aleatoric_conflict * 100)}%` }} />
          </div>
        </div>
        <div>
          <div className="flex justify-between text-xs">
            <span className="text-amber-300">Epistemic Missingness (E_m)</span>
            <span className="font-mono">{pct(uq.epistemic_uncertainty)}</span>
          </div>
          <div className="mt-1 h-2 w-full rounded bg-slate-800">
            <div className="h-2 rounded bg-amber-500" style={{ width: `${Math.min(100, uq.epistemic_uncertainty * 100)}%` }} />
          </div>
        </div>
      </div>

      <ConformalSetCard
        labels={uq.conformal_prediction_set}
        alphaT={uq.alpha_t}
        qHat={uq.q_hat}
        coldStart={uq.cold_start}
      />

      <MissingnessSlider />
    </div>
  );
};
