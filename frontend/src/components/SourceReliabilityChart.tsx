import React from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { useTrustChainStore } from "../store/useTrustChainStore";

export const SourceReliabilityChart: React.FC = () => {
  const { sources } = useTrustChainStore();
  if (!sources || sources.length === 0) return null;

  const data = sources.map((s) => ({
    source_id: s.source_id,
    reliability: Number(s.reliability.toFixed(4)),
  }));

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
      <div className="mb-2 text-xs font-semibold text-slate-200">Source Reliability Posteriors (α / (α + β))</div>
      <div className="h-40 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data}>
            <XAxis dataKey="source_id" tick={{ fill: "#94a3b8", fontSize: 9 }} interval={0} angle={-12} textAnchor="end" height={45} />
            <YAxis domain={[0, 1]} tick={{ fill: "#94a3b8", fontSize: 10 }} />
            <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 11 }} />
            <Bar dataKey="reliability" fill="#38bdf8" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
