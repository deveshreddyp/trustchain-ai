import React from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine } from "recharts";

interface Props {
  waterfall: { node_id: string; label: string; phi: number }[];
}

export const ShapWaterfall: React.FC<Props> = ({ waterfall }) => {
  if (!waterfall || waterfall.length === 0) return null;
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
      <div className="mb-2 text-xs font-semibold text-slate-200">Exact Linear-Logit SHAP Attribution (φ)</div>
      <div className="h-44 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={waterfall} layout="vertical" margin={{ left: 10, right: 16 }}>
            <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 10 }} />
            <YAxis type="category" dataKey="node_id" tick={{ fill: "#cbd5e1", fontSize: 11 }} width={64} />
            <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
            <ReferenceLine x={0} stroke="#475569" />
            <Bar dataKey="phi" radius={[4, 4, 4, 4]}>
              {waterfall.map((item) => (
                <Cell key={item.node_id} fill={item.phi >= 0 ? "#10b981" : "#ef4444"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
