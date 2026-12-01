import React from "react";

interface Props {
  labels: string[];
  alphaT: number;
  qHat: number;
  coldStart?: boolean;
}

export const ConformalSetCard: React.FC<Props> = ({ labels, alphaT, qHat, coldStart }) => {
  const isAmbiguous = labels.length === 2;
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-200">Conformal Prediction Set (Γ)</span>
        <span className="font-mono text-[11px] text-slate-400">
          α={alphaT.toFixed(3)} · q̂={qHat.toFixed(3)}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {labels.length === 0 && (
          <span className="rounded-full bg-rose-900/60 px-2.5 py-0.5 text-xs font-medium text-rose-200">
            EMPTY SET (Abstain)
          </span>
        )}
        {labels.map((lbl) => (
          <span
            key={lbl}
            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
              lbl === "APPROVE"
                ? "bg-emerald-900/70 text-emerald-300 border border-emerald-700"
                : "bg-rose-900/70 text-rose-300 border border-rose-700"
            }`}
          >
            {lbl}
          </span>
        ))}
        {isAmbiguous && (
          <span className="rounded bg-amber-900/60 px-2 py-0.5 text-[11px] font-medium text-amber-300">
            Ambiguous → Escalated
          </span>
        )}
        {coldStart && (
          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">
            Cold-start split
          </span>
        )}
      </div>
    </div>
  );
};
