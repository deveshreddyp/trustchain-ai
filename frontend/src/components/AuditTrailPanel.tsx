import React, { useState } from "react";
import { Download, ChevronDown, ChevronRight } from "lucide-react";
import { useTrustChainStore } from "../store/useTrustChainStore";

const STAGES = [
  { key: "1_evidence_used", label: "1. Evidence Used", timingKey: "extract_evidence" },
  { key: "2_reasoning_path", label: "2. Reasoning Path", timingKey: "build_reasoning_path" },
  { key: "3_uncertainty", label: "3. Uncertainty & Missingness", timingKey: "quantify_uncertainty" },
  { key: "4_conflicting_evidence", label: "4. Conflicting Evidence", timingKey: "detect_conflicts" },
  { key: "5_policy_constraints", label: "5. Policy Constraints", timingKey: "evaluate_policies" },
  { key: "6_decision", label: "6. Decision & Seal", timingKey: "emit_decision" },
  { key: "7_post_decision_outcome", label: "7. Post-Decision Outcome", timingKey: "await_outcome_feedback" },
];

export const AuditTrailPanel: React.FC = () => {
  const { trace, timings } = useTrustChainStore();
  const [open, setOpen] = useState<Record<string, boolean>>({
    "4_conflicting_evidence": true,
    "5_policy_constraints": true,
    "6_decision": true,
  });

  if (!trace) {
    return (
      <div className="p-6 text-sm text-slate-400">
        Click <span className="font-semibold text-indigo-400">Run Decision</span> to generate a 7-stage tamper-evident audit trace.
      </div>
    );
  }

  const downloadJsonLd = () => {
    const blob = new Blob([JSON.stringify(trace, null, 2)], { type: "application/ld+json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${trace.trace_id}.jsonld.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/70 p-3">
        <div>
          <div className="font-mono text-xs text-slate-400">{trace.trace_id}</div>
          <div className="text-sm font-semibold text-white">
            Verdict: <span className="text-amber-400">{trace["6_decision"]?.verdict}</span>
          </div>
          <div className="text-[11px] text-slate-400">
            Total pipeline latency: <span className="font-mono text-emerald-400">{timings.total_ms ?? "—"} ms</span>
          </div>
        </div>
        <button
          onClick={downloadJsonLd}
          className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
        >
          <Download className="h-3.5 w-3.5" />
          Download JSON-LD
        </button>
      </div>

      {STAGES.map((s) => {
        const isOpen = !!open[s.key];
        const ms = timings[s.timingKey];
        return (
          <div key={s.key} className="rounded-lg border border-slate-800 bg-slate-900/50">
            <button
              onClick={() => setOpen((o) => ({ ...o, [s.key]: !o[s.key] }))}
              className="flex w-full items-center justify-between px-3 py-2.5 text-left text-xs font-semibold text-slate-200 hover:bg-slate-800/60"
            >
              <span className="flex items-center gap-2">
                {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                {s.label}
              </span>
              {ms !== undefined && <span className="font-mono text-[11px] text-slate-400">{ms} ms</span>}
            </button>
            {isOpen && (
              <pre className="max-h-60 overflow-auto border-t border-slate-800 bg-obsidian p-3 font-mono text-[11px] text-slate-300">
                {JSON.stringify(trace[s.key], null, 2)}
              </pre>
            )}
          </div>
        );
      })}
    </div>
  );
};
