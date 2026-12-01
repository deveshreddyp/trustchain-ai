import React from "react";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { useTrustChainStore } from "../store/useTrustChainStore";

export const CalibrationChart: React.FC = () => {
  const { replayResult, metricsData } = useTrustChainStore();
  const series = replayResult?.steps || metricsData?.history || [];
  if (series.length === 0) {
    return (
      <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs text-slate-400">
        Run the 50-case outcome replay to plot live ECE & Brier calibration curves.
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
      <div className="mb-2 flex items-center justify-between text-xs">
        <span className="font-semibold text-slate-200">Held-Out ECE & Brier Trajectory</span>
        {replayResult && (
          <span className="font-mono text-[11px] text-emerald-400">
            Cov: {(replayResult.coverage_after * 100).toFixed(1)}% · T={replayResult.temperature_after}
          </span>
        )}
      </div>
      <div className="h-44 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={series}>
            <XAxis dataKey={replayResult ? "step" : "seq"} tick={{ fill: "#94a3b8", fontSize: 10 }} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} domain={[0, "auto"]} />
            <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 11 }} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Line type="monotone" dataKey="ece" stroke="#38bdf8" dot={false} strokeWidth={2} name="ECE" />
            <Line type="monotone" dataKey="brier" stroke="#a78bfa" dot={false} strokeWidth={2} name="Brier" />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
