import React from "react";
import { AlertTriangle, ShieldCheck, ShieldOff } from "lucide-react";
import { useTrustChainStore } from "../store/useTrustChainStore";

export const BaselineComparisonCard: React.FC = () => {
  const { trace } = useTrustChainStore();
  if (!trace) return null;

  const decision = trace["6_decision"] || {};
  const uq = trace["3_uncertainty"] || {};
  const conflicts: any[] = trace["4_conflicting_evidence"] || [];
  const policies: any[] = trace["5_policy_constraints"] || [];

  const verdict: string = decision.verdict || "UNKNOWN";
  const confPct =
    typeof uq.calibrated_confidence === "number"
      ? `${(uq.calibrated_confidence * 100).toFixed(1)}%`
      : "—";

  const numericDivs = conflicts
    .map((c) => c.numeric_divergence_pct)
    .filter((v): v is number => typeof v === "number");
  const maxDiv = numericDivs.length > 0 ? Math.max(...numericDivs) : null;

  const hardVetoes = policies.filter((p) => p.status === "HARD_VETO");
  const softWarns = policies.filter((p) => p.status === "SOFT_WARN");

  const isApprove = verdict === "APPROVE";

  return (
    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
      {/* Left: Illustrative Static Baseline */}
      <div className="rounded-lg border border-slate-700/80 bg-slate-900/60 p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-400">
            <ShieldOff className="h-3.5 w-3.5 text-slate-500" />
            Unverified Black-Box LLM
          </span>
          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[9px] font-medium uppercase text-slate-400">
            Illustrative Baseline
          </span>
        </div>
        <div className="mt-2 rounded border border-slate-800 bg-slate-950/70 px-2.5 py-2 text-xs text-slate-300">
          <div className="font-semibold text-amber-300">Typical LLM Output: APPROVE</div>
          <div className="mt-1 text-[11px] text-slate-400">
            No provenance, no conflict check, no policy veto
          </div>
        </div>
      </div>

      {/* Right: Live Computed TrustChain AI */}
      <div
        className={`rounded-lg border p-3 ${
          isApprove
            ? "border-emerald-700/80 bg-emerald-950/25"
            : "border-indigo-700/80 bg-indigo-950/25"
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-indigo-300">
            <ShieldCheck className="h-3.5 w-3.5 text-indigo-400" />
            TrustChain AI — Live Computed
          </span>
          <span className="rounded bg-indigo-900/70 px-1.5 py-0.5 font-mono text-[9px] text-indigo-200">
            {trace.extraction_backend || "fixture"} · {trace.nli_backend || "onnx"}
          </span>
        </div>

        <div className="mt-2 grid grid-cols-2 gap-1.5 text-[11px]">
          <div className="rounded bg-slate-950/70 px-2 py-1">
            <div className="text-[10px] text-slate-400">Verdict</div>
            <div className={`font-mono font-bold ${isApprove ? "text-emerald-300" : "text-amber-300"}`}>
              {verdict}
            </div>
          </div>
          <div className="rounded bg-slate-950/70 px-2 py-1">
            <div className="text-[10px] text-slate-400">Calibrated C</div>
            <div className="font-mono font-bold text-white">{confPct}</div>
          </div>
          <div className="rounded bg-slate-950/70 px-2 py-1">
            <div className="text-[10px] text-slate-400">Conflicts</div>
            <div className={`font-mono font-semibold ${conflicts.length > 0 ? "text-rose-300" : "text-emerald-300"}`}>
              {conflicts.length}
              {maxDiv !== null ? ` (${maxDiv.toFixed(2)}% div)` : ""}
            </div>
          </div>
          <div className="rounded bg-slate-950/70 px-2 py-1">
            <div className="text-[10px] text-slate-400">Policy Gate</div>
            <div className="font-mono font-semibold">
              {hardVetoes.length > 0 ? (
                <span className="inline-flex items-center gap-1 text-rose-300">
                  <AlertTriangle className="h-3 w-3" />
                  HARD_VETO ({hardVetoes.length})
                </span>
              ) : softWarns.length > 0 ? (
                <span className="text-amber-300">SOFT_WARN ({softWarns.length})</span>
              ) : (
                <span className="text-emerald-300">PASS</span>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
