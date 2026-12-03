# TrustChain AI — 3-Minute Live Pitch Script

*Every number below is produced live on a fresh `python -m app.sim.reset_demo` database (`SEED=42`, `OFFLINE_MODE=true`, local CPU `onnx` NLI backend).*

## 0:00–0:30 — The Problem
> "Ask a standard LLM to underwrite a ₹25 Lakh B2B credit line and it says `APPROVE` — even when the applicant's bank statement is missing nearly half of the revenue they declared to the GST portal. Would you sign off ₹25 Lakhs on a black-box verdict?"

## 0:30–1:15 — Audit & Conflict Detection (Hero Case)
1. Select **B2B Credit (Hero)** and click **Run Decision**.
2. Point to the **Evidence Graph** on the left (revealing stage-by-stage `Source -> Evidence -> Reasoning -> Policy -> Decision`): every claim links to its source (`gst_portal_api`, `applicant_bank_pdf`, `cibil_bureau_api`, `ecourts_gov_api`) with real SHA-256 document hashes and locators.
3. Point to the pulsing red **CONFLICTS_WITH** edge:
   - GST GSTR-3B turnover: **₹1.82 Cr (`18,200,000`)** vs. Bank inflows: **₹94.5 L (`9,450,000`)**.
   - Computed divergence: **48.08%** (`HIGH` severity, `P_c = 0.4534`).
   - Resolution uses `CONSERVATIVE_LOWER_BOUND`, giving verified DSCR = **1.3125x** (below the 1.35x threshold).
4. Point to the **Baseline Comparison Card** & badges in **Audit Trail**: Unverified Black-Box LLM (`APPROVE`) vs. TrustChain AI (`MANUAL_ESCROW_REVIEW`, `HARD_VETO` on `POL_CREDIT_04`).

## 1:15–2:00 — Uncertainty, What-If & Custom Q&A
1. Open the **Uncertainty** tab:
   - Raw scaled probability `p = 33.4%`, shrunk toward `0.5` by aleatoric conflict (`45.3%`) and epistemic missingness (`35.0%`) -> Calibrated Confidence **`C = 45.0%`**.
   - Conformal prediction set: **`[APPROVE, REJECT]`** (Ambiguous -> escalated).
   - Missing `secondary_escrow_bank_statement` has a **46.8%** Monte Carlo counterfactual flip probability (500 draws, optimistic verdict: `APPROVE`).
2. Toggle `secondary_escrow_bank_statement` from **MISSING** to **VERIFIED** in the What-If simulator:
   - Divergence drops to **6.87%**, DSCR rises to **2.3542x**, raw `p` rises to **83.2%**, calibrated confidence rises to **78.3%**, conformal set narrows to **`[APPROVE]`**, `POL_CREDIT_04` flips to **`PASS`**, and simulated verdict flips to **`APPROVE`** (clearly marked *Simulation — not recorded*).
3. *(Optional Judge Q&A)* Click **Custom Case** in the top bar to edit domain fields live or paste raw JSON/text (`extraction_backend="manual"` 100% offline).

## 2:00–2:45 — Closed-Loop Learning
1. Open **Outcome & Learning** and click **Fraud / Default Confirmed (`y=0`)**:
   - Classified as **`TRUE_NEGATIVE`** (`Brier = 0.2025`) with Error Mode **`SOURCE_DISCREPANCY_CAUGHT`** highlighting node `ev_002` in the graph and showing the exact linear-logit SHAP waterfall.
   - `applicant_bank_pdf` Beta trust immediately drops from **`0.7500`** (`12/16`) to **`0.6667`** (`12/18`).
2. Click **Replay 50 Outcomes**:
   - Watch `applicant_bank_pdf` settle at **`0.7105`** (standalone reset-demo replay: **`0.7297`**), post-shrinkage temperature adapt to **`T = 0.67`** (standalone: **`T = 0.71`**), and empirical conformal coverage hold at **`89.0%`** (standalone: **`91.0%`**, within the `90% ± 5%` target).

## 2:45–3:00 — Cryptographic Tamper Proof
1. Open the **Integrity** tab.
2. Change `18200000` to `18200001` in the JSON trace and click **Verify Integrity**.
3. The verifier immediately flags **TAMPERING DETECTED** and pinpoints **`1_evidence_used[0] -> 1_evidence_used[0].extracted_value`** while confirming the append-only SQLite ledger hash-chain remains intact.
