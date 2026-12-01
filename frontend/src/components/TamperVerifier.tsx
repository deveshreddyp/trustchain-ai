import React, { useEffect, useState } from "react";
import { ShieldCheck, ShieldX } from "lucide-react";
import { api } from "../api/client";
import { useTrustChainStore } from "../store/useTrustChainStore";

export const TamperVerifier: React.FC = () => {
  const { trace } = useTrustChainStore();
  const [editorText, setEditorText] = useState("");
  const [result, setResult] = useState<any>(null);
  const [chainResult, setChainResult] = useState<any>(null);
  const [parseErr, setParseErr] = useState<string | null>(null);

  useEffect(() => {
    if (trace) {
      setEditorText(JSON.stringify(trace, null, 2));
      setResult(null);
      setParseErr(null);
    }
  }, [trace]);

  if (!trace) {
    return <div className="p-6 text-sm text-slate-400">Run a decision to verify its cryptographic Merkle seal.</div>;
  }

  const verify = async () => {
    setParseErr(null);
    try {
      const parsed = JSON.parse(editorText);
      const [v, ch] = await Promise.all([api.verifyTrace(trace.trace_id, parsed), api.verifyChain()]);
      setResult(v);
      setChainResult(ch);
    } catch (e: any) {
      setParseErr(e.message);
    }
  };

  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold text-slate-200">
          Editable Trace JSON (edit any digit to test tamper detection)
        </div>
        <button
          onClick={verify}
          className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          Verify Integrity
        </button>
      </div>

      {parseErr && (
        <div className="rounded bg-rose-950/70 p-2 text-xs text-rose-300">JSON Error: {parseErr}</div>
      )}

      {result && (
        <div
          className={`rounded-lg border p-3 text-xs ${
            result.valid
              ? "border-emerald-700 bg-emerald-950/40 text-emerald-200"
              : "border-rose-700 bg-rose-950/50 text-rose-200"
          }`}
        >
          <div className="flex items-center gap-2 font-bold">
            {result.valid ? (
              <>
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                SEAL VALID — RFC 8785 Merkle Root & Chain Verified
              </>
            ) : (
              <>
                <ShieldX className="h-4 w-4 text-rose-400" />
                TAMPERING DETECTED — Pinpointed Modified Node(s)
              </>
            )}
          </div>
          <div className="mt-1 font-mono text-[10px] opacity-80 break-all">
            merkle_root: {result.merkle_root}
          </div>
          {!result.valid && result.tampered?.length > 0 && (
            <ul className="mt-2 space-y-1 font-mono text-[11px] text-rose-300">
              {result.tampered.map((t: any, i: number) => (
                <li key={i} className="rounded bg-rose-950 px-2 py-1">
                  Stage: <b>{t.stage}</b> {t.index !== null ? `[${t.index}]` : ""} → Field: <b>{t.field_path}</b>
                </li>
              ))}
            </ul>
          )}
          {chainResult && (
            <div className="mt-2 text-[11px] text-slate-300">
              Ledger Hash-Chain: {chainResult.valid ? `INTACT (${chainResult.total_records} records)` : `BROKEN at seq ${chainResult.first_broken_seq}`}
            </div>
          )}
        </div>
      )}

      <textarea
        value={editorText}
        onChange={(e) => setEditorText(e.target.value)}
        className="h-96 w-full rounded-lg border border-slate-800 bg-obsidian p-3 font-mono text-[11px] text-slate-200 focus:border-indigo-500 focus:outline-none"
      />
    </div>
  );
};
