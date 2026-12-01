import React, { useState } from "react";
import { api } from "../api/client";
import { useTrustChainStore } from "../store/useTrustChainStore";
import { ShapWaterfall } from "./ShapWaterfall";
import { SimulatorPanel } from "./SimulatorPanel";
import { CalibrationChart } from "./CalibrationChart";
import { SourceReliabilityChart } from "./SourceReliabilityChart";

export const OutcomePanel: React.FC = () => {
  const { trace, outcomeResult, setOutcomeResult, setHighlightedNodeId, setSources, setError } =
    useTrustChainStore();
  const [busy, setBusy] = useState(false);

  const submit = async (label: 0 | 1, text: string) => {
    if (!trace) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.recordOutcome(trace.trace_id, {
        ground_truth_label: label,
        actual_outcome: text,
        verified_sources:
          trace.domain_pack === "b2b_credit_underwriting"
            ? { gst_portal_api: true, applicant_bank_pdf: label === 1 }
            : undefined,
      });
      setOutcomeResult(res);
      setHighlightedNodeId(res.error_attribution?.attributed_node || null);
      const s = await api.sources();
      setSources(s.sources);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 p-4">
      {trace && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3 space-y-2">
          <div className="text-xs font-semibold text-slate-200">Record Post-Decision Ground Truth</div>
          <div className="flex gap-2">
            <button
              disabled={busy}
              onClick={() => submit(0, "Fraud / Default Confirmed (y=0)")}
              className="flex-1 rounded-lg bg-rose-700 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-600 disabled:opacity-50"
            >
              Fraud / Default Confirmed (y=0)
            </button>
            <button
              disabled={busy}
              onClick={() => submit(1, "Repaid / Legitimate (y=1)")}
              className="flex-1 rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-600 disabled:opacity-50"
            >
              Repaid / Legitimate (y=1)
            </button>
          </div>
        </div>
      )}

      {outcomeResult && (
        <div className="space-y-3 rounded-lg border border-indigo-800/70 bg-slate-900/80 p-3 text-xs">
          <div className="flex justify-between">
            <span className="font-semibold text-indigo-300">{outcomeResult.outcome_class}</span>
            <span className="font-mono text-slate-300">Brier: {outcomeResult.brier}</span>
          </div>
          <div>
            Error Mode:{" "}
            <span className="font-bold text-amber-300">{outcomeResult.error_attribution?.primary_mode}</span>
            {outcomeResult.error_attribution?.attributed_node && (
              <span className="ml-2 rounded bg-rose-900/70 px-1.5 py-0.5 font-mono text-[11px] text-rose-200">
                Node: {outcomeResult.error_attribution.attributed_node}
              </span>
            )}
          </div>
          <div className="text-slate-400">{outcomeResult.error_attribution?.explanation}</div>
          <ShapWaterfall waterfall={outcomeResult.error_attribution?.waterfall || []} />
        </div>
      )}

      <SimulatorPanel />
      <CalibrationChart />
      <SourceReliabilityChart />
    </div>
  );
};
