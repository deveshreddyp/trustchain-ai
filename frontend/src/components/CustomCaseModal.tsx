import React, { useEffect, useState } from "react";
import { FileEdit, Play, X } from "lucide-react";
import { api } from "../api/client";
import { useTrustChainStore } from "../store/useTrustChainStore";

interface CustomCaseModalProps {
  open: boolean;
  onClose: () => void;
}

type InputMode = "fields" | "raw";

const RAW_JSON_TEMPLATE = JSON.stringify(
  [
    {
      claim: "GST GSTR-3B filing reports Q3 2026 quarterly taxable turnover of INR 18,200,000.",
      attribute_key: "quarterly_turnover_inr",
      scope: { period: "2026-Q3", entity: "Custom Judge Case" },
      extracted_value: 18200000,
      unit: "INR",
      source_id: "gst_portal_api",
      source_type: "GOVERNMENT_API",
      locator: "custom_gst.json#$.taxable_turnover_inr",
    },
    {
      claim: "Primary bank statement shows Q3 2026 verified credit inflows of INR 16,950,000.",
      attribute_key: "credit_inflows_inr",
      scope: { period: "2026-Q3", entity: "Custom Judge Case" },
      extracted_value: 16950000,
      unit: "INR",
      source_id: "applicant_bank_pdf",
      source_type: "UPLOADED_PDF",
      locator: "custom_bank.txt#page=1",
    },
    {
      claim: "Monthly scheduled debt service obligation is INR 2,400,000.",
      attribute_key: "monthly_debt_service_inr",
      scope: { period: "2026-Q3", entity: "Custom Judge Case" },
      extracted_value: 2400000,
      unit: "INR",
      source_id: "applicant_bank_pdf",
      source_type: "UPLOADED_PDF",
      locator: "custom_bank.txt#page=2",
    },
    {
      claim: "Commercial credit bureau score is 768 out of 900.",
      attribute_key: "bureau_score",
      scope: { period: "2026-Q3", entity: "Custom Judge Case" },
      extracted_value: 768,
      unit: "score",
      source_id: "cibil_bureau_api",
      source_type: "CREDIT_BUREAU",
      locator: "custom_bureau.json#$.score",
    },
    {
      claim: "eCourts/NCLT registry shows 0 active litigation proceedings.",
      attribute_key: "active_litigation_count",
      scope: { period: "2026-Q3", entity: "Custom Judge Case" },
      extracted_value: 0,
      unit: "count",
      source_id: "ecourts_gov_api",
      source_type: "GOVERNMENT_API",
      locator: "custom_litigation.json#$.active_litigation_count",
    },
  ],
  null,
  2
);

export const CustomCaseModal: React.FC<CustomCaseModalProps> = ({ open, onClose }) => {
  const { domainPack, health, setEvaluation, setSources, setError } = useTrustChainStore();
  const [mode, setMode] = useState<InputMode>("fields");
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  // B2B Credit fields
  const [creditEntity, setCreditEntity] = useState("Apex Precision Components");
  const [creditPeriod, setCreditPeriod] = useState("2026-Q3");
  const [gstTurnover, setGstTurnover] = useState("18200000");
  const [bankInflows, setBankInflows] = useState("9450000");
  const [debtService, setDebtService] = useState("2400000");
  const [bureauScore, setBureauScore] = useState("768");
  const [litigationCount, setLitigationCount] = useState("0");

  // Clinical Prior Auth fields
  const [clinEntity, setClinEntity] = useState("PT-9041");
  const [clinPeriod, setClinPeriod] = useState("2026-11");
  const [lesionMm, setLesionMm] = useState("34");
  const [ecogGrade, setEcogGrade] = useState("1");
  const [priorTherapyFailed, setPriorTherapyFailed] = useState("1");

  // FinTech AML fields
  const [amlEntity, setAmlEntity] = useState("MCH-7721");
  const [amlPeriod, setAmlPeriod] = useState("2026-11");
  const [regCountry, setRegCountry] = useState("IN");
  const [telCountry, setTelCountry] = useState("CY");
  const [payoutUsd, setPayoutUsd] = useState("42000");
  const [velocity24h, setVelocity24h] = useState("4");
  const [sanctionsScore, setSanctionsScore] = useState("0.97");

  // Raw JSON / Text
  const [rawInput, setRawInput] = useState(RAW_JSON_TEMPLATE);

  useEffect(() => {
    setLocalError(null);
  }, [open, domainPack, mode]);

  if (!open) return null;

  const parseNum = (val: string, label: string): number => {
    const n = Number(val);
    if (!Number.isFinite(n)) {
      throw new Error(`Invalid numeric value for ${label}`);
    }
    return n;
  };

  const buildStructuredDocuments = (): Record<string, any>[] => {
    if (domainPack === "b2b_credit_underwriting") {
      const scope = { period: creditPeriod.trim() || "2026-Q3", entity: creditEntity.trim() || "Custom Entity" };
      const gst = parseNum(gstTurnover, "GST Turnover");
      const bank = parseNum(bankInflows, "Bank Inflows");
      const debt = parseNum(debtService, "Monthly Debt Service");
      const bureau = parseNum(bureauScore, "Bureau Score");
      const lit = parseNum(litigationCount, "Active Litigations");
      return [
        {
          claim: `GST GSTR-3B filing reports ${scope.period} quarterly taxable turnover of INR ${gst.toLocaleString("en-US")}.`,
          attribute_key: "quarterly_turnover_inr",
          scope,
          extracted_value: gst,
          unit: "INR",
          source_id: "gst_portal_api",
          source_type: "GOVERNMENT_API",
          locator: "manual_input#quarterly_turnover_inr",
        },
        {
          claim: `Primary bank statement shows ${scope.period} verified credit inflows of INR ${bank.toLocaleString("en-US")}.`,
          attribute_key: "credit_inflows_inr",
          scope,
          extracted_value: bank,
          unit: "INR",
          source_id: "applicant_bank_pdf",
          source_type: "UPLOADED_PDF",
          locator: "manual_input#credit_inflows_inr",
        },
        {
          claim: `Monthly scheduled debt service obligation is INR ${debt.toLocaleString("en-US")}.`,
          attribute_key: "monthly_debt_service_inr",
          scope,
          extracted_value: debt,
          unit: "INR",
          source_id: "applicant_bank_pdf",
          source_type: "UPLOADED_PDF",
          locator: "manual_input#monthly_debt_service_inr",
        },
        {
          claim: `Commercial credit bureau score is ${bureau} out of 900.`,
          attribute_key: "bureau_score",
          scope,
          extracted_value: bureau,
          unit: "score",
          source_id: "cibil_bureau_api",
          source_type: "CREDIT_BUREAU",
          locator: "manual_input#bureau_score",
        },
        {
          claim: `eCourts/NCLT registry shows ${lit} active litigation or insolvency proceedings.`,
          attribute_key: "active_litigation_count",
          scope,
          extracted_value: lit,
          unit: "count",
          source_id: "ecourts_gov_api",
          source_type: "GOVERNMENT_API",
          locator: "manual_input#active_litigation_count",
        },
      ];
    }

    if (domainPack === "clinical_prior_auth") {
      const scope = { period: clinPeriod.trim() || "2026-11", entity: clinEntity.trim() || "PT-CUSTOM" };
      const lesion = parseNum(lesionMm, "Tumor Lesion (mm)");
      const ecog = parseNum(ecogGrade, "ECOG Grade");
      const prior = parseNum(priorTherapyFailed, "Prior Therapy Failed");
      return [
        {
          claim: `CT radiology summary confirms measurable target tumor lesion of ${lesion} mm.`,
          attribute_key: "tumor_lesion_mm",
          scope,
          extracted_value: lesion,
          unit: "mm",
          source_id: "hospital_ehr_radiology",
          source_type: "EHR_SYSTEM",
          locator: "manual_input#tumor_lesion_mm",
        },
        {
          claim: `Oncology EHR records ECOG performance status grade ${ecog}.`,
          attribute_key: "ecog_performance_status",
          scope,
          extracted_value: ecog,
          unit: "grade",
          source_id: "hospital_ehr_oncology",
          source_type: "EHR_SYSTEM",
          locator: "manual_input#ecog_performance_status",
        },
        {
          claim: `Prior-line therapy failure flag recorded as ${prior}.`,
          attribute_key: "prior_line_therapy_failed",
          scope,
          extracted_value: prior,
          unit: "flag",
          source_id: "hospital_ehr_oncology",
          source_type: "EHR_SYSTEM",
          locator: "manual_input#prior_line_therapy_failed",
        },
      ];
    }

    const scope = { period: amlPeriod.trim() || "2026-11", entity: amlEntity.trim() || "MCH-CUSTOM" };
    const reg = regCountry.trim().toUpperCase() || "IN";
    const tel = telCountry.trim().toUpperCase() || "IN";
    const usd = parseNum(payoutUsd, "Payout Amount (USD)");
    const vel = parseNum(velocity24h, "24h Velocity");
    const sanc = parseNum(sanctionsScore, "Sanctions Score");
    return [
      {
        claim: `Corporate registry API confirms merchant is incorporated in (${reg}).`,
        attribute_key: "jurisdiction_country",
        scope,
        extracted_value: reg,
        unit: "ISO-2",
        source_id: "mca_corp_registry",
        source_type: "GOVERNMENT_API",
        locator: "manual_input#registered_country",
      },
      {
        claim: `KYC device telemetry resolves payout session IP geolocation to (${tel}).`,
        attribute_key: "jurisdiction_country",
        scope,
        extracted_value: tel,
        unit: "ISO-2",
        source_id: "kyc_device_telemetry",
        source_type: "PAYMENT_LOG",
        locator: "manual_input#ip_geolocation_country",
      },
      {
        claim: `Requested cross-border settlement payout is USD ${usd.toLocaleString("en-US")}.`,
        attribute_key: "payout_amount_usd",
        scope,
        extracted_value: usd,
        unit: "USD",
        source_id: "stripe_settlement_log",
        source_type: "PAYMENT_LOG",
        locator: "manual_input#payout_amount_usd",
      },
      {
        claim: `24-hour payout velocity is ${vel} transactions.`,
        attribute_key: "velocity_24h_count",
        scope,
        extracted_value: vel,
        unit: "txns",
        source_id: "stripe_settlement_log",
        source_type: "PAYMENT_LOG",
        locator: "manual_input#velocity_24h_count",
      },
      {
        claim: `OFAC/UN/EU sanctions screening clearance score is ${sanc}.`,
        attribute_key: "sanctions_match_score",
        scope,
        extracted_value: sanc,
        unit: "score",
        source_id: "sanctions_gov_api",
        source_type: "GOVERNMENT_API",
        locator: "manual_input#sanctions_match_score",
      },
    ];
  };

  const buildRawDocuments = (): Record<string, any>[] => {
    const trimmed = rawInput.trim();
    if (!trimmed) {
      throw new Error("Please paste structured JSON claims or raw document text.");
    }
    if (trimmed.startsWith("[") || trimmed.startsWith("{")) {
      const parsed = JSON.parse(trimmed);
      const arr = Array.isArray(parsed) ? parsed : [parsed];
      if (arr.length === 0) {
        throw new Error("JSON document array cannot be empty.");
      }
      return arr;
    }
    return [{ raw_text: trimmed, filename: "judge_pasted_document.txt" }];
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    setBusy(true);
    try {
      const docs = mode === "fields" ? buildStructuredDocuments() : buildRawDocuments();
      const res = await api.evaluate(domainPack, false, docs);
      setEvaluation(res.trace, res.graph, res.timings_ms);
      const s = await api.sources();
      setSources(s.sources);
      setError(null);
      onClose();
    } catch (err: any) {
      setLocalError(err?.message || "Failed to evaluate custom case");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-xl border border-slate-700 bg-panel shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <FileEdit className="h-4 w-4 text-indigo-400" />
            <h2 className="text-sm font-bold text-white">Custom Case Evaluation</h2>
            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
              {domainPack}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          <div className="flex gap-2 rounded-lg border border-slate-800 bg-slate-900/70 p-1">
            <button
              type="button"
              onClick={() => setMode("fields")}
              className={`flex-1 rounded-md py-1.5 text-xs font-semibold transition ${
                mode === "fields" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Structured Fields (Offline Manual)
            </button>
            <button
              type="button"
              onClick={() => setMode("raw")}
              className={`flex-1 rounded-md py-1.5 text-xs font-semibold transition ${
                mode === "raw" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Paste JSON / Raw Text
            </button>
          </div>

          {mode === "fields" ? (
            <div className="space-y-3">
              {domainPack === "b2b_credit_underwriting" && (
                <>
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">
                      Edit B2B credit evidence inputs (submits with <code className="text-indigo-300">extraction_backend=manual</code>).
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setGstTurnover("18200000");
                        setBankInflows("16950000");
                        setDebtService("2400000");
                        setBureauScore("768");
                        setLitigationCount("0");
                      }}
                      className="rounded border border-emerald-800 bg-emerald-950/50 px-2 py-0.5 text-[10px] font-medium text-emerald-300 hover:bg-emerald-900/60"
                    >
                      Fill Reconciled Escrow Values
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <FieldInput label="Entity Name" value={creditEntity} onChange={setCreditEntity} />
                    <FieldInput label="Scope Period" value={creditPeriod} onChange={setCreditPeriod} />
                    <FieldInput label="GST Turnover (INR)" value={gstTurnover} onChange={setGstTurnover} type="number" />
                    <FieldInput label="Bank Inflows (INR)" value={bankInflows} onChange={setBankInflows} type="number" />
                    <FieldInput label="Monthly Debt Service (INR)" value={debtService} onChange={setDebtService} type="number" />
                    <FieldInput label="Bureau Score (0–900)" value={bureauScore} onChange={setBureauScore} type="number" />
                    <FieldInput label="Active Litigations" value={litigationCount} onChange={setLitigationCount} type="number" />
                  </div>
                </>
              )}

              {domainPack === "clinical_prior_auth" && (
                <div className="grid grid-cols-2 gap-3">
                  <FieldInput label="Patient ID" value={clinEntity} onChange={setClinEntity} />
                  <FieldInput label="Scope Period" value={clinPeriod} onChange={setClinPeriod} />
                  <FieldInput label="Tumor Lesion (mm)" value={lesionMm} onChange={setLesionMm} type="number" />
                  <FieldInput label="ECOG Grade (0–4)" value={ecogGrade} onChange={setEcogGrade} type="number" />
                  <FieldInput label="Prior Therapy Failed (0/1)" value={priorTherapyFailed} onChange={setPriorTherapyFailed} type="number" />
                </div>
              )}

              {domainPack === "fintech_aml_payout" && (
                <div className="grid grid-cols-2 gap-3">
                  <FieldInput label="Merchant ID" value={amlEntity} onChange={setAmlEntity} />
                  <FieldInput label="Scope Period" value={amlPeriod} onChange={setAmlPeriod} />
                  <FieldInput label="Registry Country (ISO-2)" value={regCountry} onChange={setRegCountry} />
                  <FieldInput label="Telemetry IP Country (ISO-2)" value={telCountry} onChange={setTelCountry} />
                  <FieldInput label="Payout Amount (USD)" value={payoutUsd} onChange={setPayoutUsd} type="number" />
                  <FieldInput label="24h Velocity (txns)" value={velocity24h} onChange={setVelocity24h} type="number" />
                  <FieldInput label="Sanctions Clearance (0–1)" value={sanctionsScore} onChange={setSanctionsScore} type="number" step="0.01" />
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-2">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>
                  Paste a JSON claim array (runs 100% offline as <code className="text-indigo-300">manual</code>) or raw text
                  {health?.offline_mode
                    ? " (offline mode: raw text falls back to fixtures)."
                    : " (uses Gemini 2.5 Flash if configured)."}
                </span>
                <button
                  type="button"
                  onClick={() => setRawInput(RAW_JSON_TEMPLATE)}
                  className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] text-slate-300 hover:bg-slate-800"
                >
                  Load JSON Template
                </button>
              </div>
              <textarea
                value={rawInput}
                onChange={(e) => setRawInput(e.target.value)}
                rows={11}
                spellCheck={false}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
                placeholder='[{"claim": "...", "attribute_key": "...", "source_id": "...", "source_type": "GOVERNMENT_API", ...}] or raw document text...'
              />
            </div>
          )}

          {localError && (
            <div className="rounded-lg border border-rose-800 bg-rose-950/60 px-3 py-2 text-xs text-rose-200">
              {localError}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 border-t border-slate-800 pt-3">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {busy ? "Evaluating..." : "Evaluate Custom Case"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

interface FieldInputProps {
  label: string;
  value: string;
  onChange: (val: string) => void;
  type?: string;
  step?: string;
}

const FieldInput: React.FC<FieldInputProps> = ({ label, value, onChange, type = "text", step }) => (
  <label className="block space-y-1">
    <span className="block text-[11px] font-medium text-slate-300">{label}</span>
    <input
      type={type}
      step={step}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
    />
  </label>
);
