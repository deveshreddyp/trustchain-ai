import React, { useEffect, useState } from "react";
import { FileEdit, Play, RotateCcw, Shield } from "lucide-react";
import { api } from "./api/client";
import { useAuditStream } from "./hooks/useAuditStream";
import { RightTab, useTrustChainStore } from "./store/useTrustChainStore";
import { EvidenceGraph } from "./components/EvidenceGraph";
import { AuditTrailPanel } from "./components/AuditTrailPanel";
import { UncertaintyPanel } from "./components/UncertaintyPanel";
import { OutcomePanel } from "./components/OutcomePanel";
import { TamperVerifier } from "./components/TamperVerifier";
import { ConflictInjectorButton } from "./components/ConflictInjectorButton";
import { CustomCaseModal } from "./components/CustomCaseModal";

const DOMAINS = [
  { id: "b2b_credit_underwriting", label: "B2B Credit (Hero)" },
  { id: "clinical_prior_auth", label: "Clinical Prior Auth" },
  { id: "fintech_aml_payout", label: "FinTech AML" },
];

const TABS: { id: RightTab; label: string }[] = [
  { id: "audit", label: "Audit Trail" },
  { id: "uncertainty", label: "Uncertainty" },
  { id: "outcome", label: "Outcome & Learning" },
  { id: "integrity", label: "Integrity" },
];

export default function App() {
  useAuditStream("global");
  const [customOpen, setCustomOpen] = useState(false);
  const {
    health,
    domainPack,
    activeTab,
    loading,
    error,
    setHealth,
    setDomainPack,
    setActiveTab,
    setLoading,
    setError,
    setEvaluation,
    setSources,
    resetSession,
  } = useTrustChainStore();

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setError(e.message));
    api.sources().then((s) => setSources(s.sources)).catch(() => {});
  }, [setHealth, setError, setSources]);

  const runDecision = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.evaluate(domainPack, false);
      setEvaluation(res.trace, res.graph, res.timings_ms);
      const s = await api.sources();
      setSources(s.sources);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const reset = async () => {
    setError(null);
    try {
      await api.resetDemo();
      resetSession();
      const s = await api.sources();
      setSources(s.sources);
    } catch (e: any) {
      setError(e?.message || "Failed to reset demo DB");
    }
  };

  return (
    <div className="flex h-screen flex-col bg-obsidian text-slate-100">
      {/* Top Bar */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-panel px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <Shield className="h-5 w-5 text-indigo-400" />
          <span className="text-sm font-bold tracking-tight text-white">TrustChain AI</span>
          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-medium text-slate-300">
            Glass-Box War Room
          </span>
          {health && (
            <span className="rounded-full border border-emerald-800 bg-emerald-950/60 px-2.5 py-0.5 font-mono text-[10px] text-emerald-300">
              {health.offline_mode ? "OFFLINE" : "ONLINE"} · NLI: {health.nli_backend}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={domainPack}
            onChange={(e) => setDomainPack(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-100 focus:border-indigo-500 focus:outline-none"
          >
            {DOMAINS.map((d) => (
              <option key={d.id} value={d.id}>
                {d.label}
              </option>
            ))}
          </select>

          <button
            disabled={loading}
            onClick={runDecision}
            className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? "Running..." : "Run Decision"}
          </button>

          <ConflictInjectorButton />

          <button
            type="button"
            onClick={() => setCustomOpen(true)}
            className="flex items-center gap-1.5 rounded-lg border border-indigo-700 bg-indigo-950/60 px-3 py-1.5 text-xs font-semibold text-indigo-200 hover:bg-indigo-900/70"
          >
            <FileEdit className="h-3.5 w-3.5 text-indigo-400" />
            Custom Case
          </button>

          <button
            onClick={reset}
            title="Reset Demo DB"
            className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:bg-slate-800"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
      </header>

      {error && (
        <div className="border-b border-rose-800 bg-rose-950/70 px-4 py-1.5 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Dual Pane: 60% EvidenceGraph | 40% Tabbed Inspector (stacks cleanly on smaller viewports) */}
      <main className="flex flex-1 flex-col overflow-hidden lg:flex-row">
        <section className="h-[45vh] w-full border-b border-slate-800 lg:h-auto lg:w-[60%] lg:border-b-0 lg:border-r">
          <EvidenceGraph />
        </section>

        <section className="flex flex-1 flex-col overflow-hidden bg-panel lg:w-[40%]">
          <nav className="flex border-b border-slate-800">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`flex-1 py-2.5 text-xs font-semibold transition ${
                  activeTab === t.id
                    ? "border-b-2 border-indigo-500 text-indigo-400 bg-slate-900/50"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>

          <div className="flex-1 overflow-y-auto">
            {activeTab === "audit" && <AuditTrailPanel />}
            {activeTab === "uncertainty" && <UncertaintyPanel />}
            {activeTab === "outcome" && <OutcomePanel />}
            {activeTab === "integrity" && <TamperVerifier />}
          </div>
        </section>
      </main>

      <CustomCaseModal open={customOpen} onClose={() => setCustomOpen(false)} />
    </div>
  );
}
