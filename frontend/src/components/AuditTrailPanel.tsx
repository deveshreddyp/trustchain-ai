import React, { useState } from "react";
import { Download, ChevronDown, ChevronRight } from "lucide-react";
import { useTrustChainStore } from "../store/useTrustChainStore";
import { BaselineComparisonCard } from "./BaselineComparisonCard";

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

  const verdict = trace["6_decision"]?.verdict || "UNKNOWN";
  const conflicts: any[] = trace["4_conflicting_evidence"] || [];
  const policies: any[] = trace["5_policy_constraints"] || [];

  const verdictBadgeClass =
    verdict === "APPROVE"
      ? "border-emerald-700 bg-emerald-950/60 text-emerald-300"
      : verdict === "ABSTAIN_MISSING_DATA"
        ? "border-amber-700 bg-amber-950/60 text-amber-300"
        : "border-rose-700 bg-rose-950/60 text-rose-300";

  return (
    <div className="space-y-3 p-4">
      <BaselineComparisonCard />

      <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/70 p-3">
        <div>
          <div className="font-mono text-xs text-slate-400">{trace.trace_id}</div>
          <div className="text-sm font-semibold text-white">
            Verdict: <span className="text-amber-400">{verdict}</span>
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

      {/* Formatted Summary Badges above collapsible raw JSON */}
      <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-900/50 p-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-bold ${verdictBadgeClass}`}>
            VERDICT: {verdict}
          </span>
          {conflicts.length === 0 ? (
            <span className="rounded-full border border-emerald-800 bg-emerald-950/50 px-2.5 py-0.5 font-mono text-[10px] text-emerald-300">
              0 CONFLICTS
            </span>
          ) : (
            conflicts.map((cf) => (
              <span
                key={cf.conflict_id}
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold ${
                  cf.severity === "HIGH"
                    ? "border-rose-700 bg-rose-950/70 text-rose-200"
                    : "border-amber-700 bg-amber-950/60 text-amber-200"
                }`}
              >
                {cf.severity} CONFLICT · {cf.attribute_key}
                {typeof cf.numeric_divergence_pct === "number" ? ` (${cf.numeric_divergence_pct}%)` : ""}
              </span>
            ))
          )}
        </div>

        {policies.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {policies.map((p) => {
              const badgeStyle =
                p.status === "PASS"
                  ? "border-emerald-800 bg-emerald-950/40 text-emerald-300"
                  : p.status === "HARD_VETO"
                    ? "border-rose-700 bg-rose-950/70 text-rose-200"
                    : "border-amber-700 bg-amber-950/50 text-amber-200";
              return (
                <span
                  key={p.policy_id}
                  title={p.rule}
                  className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${badgeStyle}`}
                >
                  {p.policy_id}: {p.status}
                </span>
              );
            })}
          </div>
        )}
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
