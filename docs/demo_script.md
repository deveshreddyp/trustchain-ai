# TrustChain AI — 3-Minute Live Pitch Script

*Every number below is produced live by a fresh `make reset-demo` run (`SEED=42`, offline mode).*

## 0:00–0:30 — The Problem
> "Ask a standard LLM to underwrite a ₹25 Lakh B2B credit line and it says `APPROVE` with 92% confidence—even when the applicant's bank statement is missing nearly half of the revenue they declared to the GST portal. Would you sign off ₹25 Lakhs on a black-box verdict?"

## 0:30–1:15 — Audit & Conflict Detection (Hero Case)
1. Select **B2B Credit (Hero)** and click **Run Decision**.
2. Point to the **Evidence Graph** on the left: every claim links to its source (`gst_portal_api`, `applicant_bank_pdf`, `cibil_bureau_api`, `ecourts_gov_api`) with real SHA-256 document hashes and locators.
3. Point to the pulsing red **CONFLICTS_WITH** edge:
   - GST GSTR-3B turnover: **₹1.82 Cr (`18,200,000`)** vs. Bank inflows: **₹94.5 L (`9,450,000`)**.
   - Computed divergence: **48.08%** (`HIGH` severity, `P_c = 0.4534`).
   - Resolution uses `CONSERVATIVE_LOWER_BOUND`, giving verified DSCR = **1.3125x** (below the 1.35x threshold).

## 1:15–2:00 — Uncertainty, What-If & Policy Gate
1. Open the **Uncertainty** tab:
   - Raw scaled probability `p = 33.3%`, shrunk toward 0.5 by aleatoric conflict (`45.3%`) and epistemic missingness (`35.0%`) -> Calibrated Confidence **`C = 44.9%`**.
   - Conformal prediction set: **`[APPROVE, REJECT]`** (Ambiguous -> escalated).
   - Missing `secondary_escrow_bank_statement` has a **46.8%** Monte Carlo counterfactual flip probability (500 draws, optimistic verdict: `APPROVE`).
2. Policy `POL_CREDIT_04` issues a **`HARD_VETO`** -> Verdict: **`MANUAL_ESCROW_REVIEW`**.
3. Toggle `secondary_escrow_bank_statement` from **MISSING** to **VERIFIED** in the What-If simulator:
   - Divergence drops to **6.87%**, DSCR rises to **2.3542x**, calibrated confidence rises to **77.7%**, conformal set becomes **`[APPROVE]`**, and simulated verdict flips to **`APPROVE`** (clearly marked *Simulation — not recorded*).

## 2:00–2:45 — Closed-Loop Learning
1. Open **Outcome & Learning** and click **Fraud / Default Confirmed (`y=0`)**:
   - Classified as **`TRUE_NEGATIVE`** with Error Mode **`SOURCE_DISCREPANCY_CAUGHT`** highlighting node `ev_002` in the graph and showing the exact linear-logit SHAP waterfall.
2. Click **Replay 50 Outcomes**:
   - Watch `applicant_bank_pdf` reliability decay from **`0.7500`** to **`0.7105`**, temperature adapt to **`T = 1.98`**, and empirical conformal coverage hold at **`88.5%`** (within the `90% ± 5%` target).

## 2:45–3:00 — Cryptographic Tamper Proof
1. Open the **Integrity** tab.
2. Change `18200000` to `18200001` in the JSON trace and click **Verify Integrity**.
3. The verifier immediately flags **TAMPERING DETECTED** and pinpoints **`1_evidence_used[0] -> 1_evidence_used[0].extracted_value`** while confirming the append-only SQLite ledger hash-chain remains intact.
