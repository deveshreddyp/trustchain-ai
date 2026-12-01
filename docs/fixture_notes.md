# Fixture & Synthetic History Notes

All demo data in TrustChain AI is synthetic and openly documented here. No demo numbers (confidence, flip probability, ECE, Brier, F1, latency) are hardcoded anywhere in the backend or frontend.

## 1. B2B Commercial Credit Hero Case (`backend/fixtures/b2b_credit/`)
- **GST GSTR-3B (`gst_gstr3b_q3.json`)**: Taxable turnover = `18,200,000` INR (₹1.82 Cr). Source: `gst_portal_api` (`GOVERNMENT_API`, prior α=36, β=2, w=0.9474).
- **Primary Bank Statement (`bank_stmt_q3.txt`)**: Verified operating inflows = `9,450,000` INR (₹94.5 L). Monthly debt service = `2,400,000` INR (quarterly = `7,200,000` INR). Source: `applicant_bank_pdf` (`UPLOADED_PDF`, prior α=12, β=4, w=0.7500).
- **Divergence arithmetic**:
  - `d_ij = |18,200,000 - 9,450,000| / 18,200,000 * 100 = 48.0769% -> 48.08%`.
  - With `tau_attr = 20.0`, `n_ij = min(1.0, 48.08 / 20.0) = 1.0`, `c_ij = 1.0` (`HIGH` severity).
  - Aleatoric penalty `P_c = 1 - exp(-0.85 * 0.947368 * 0.75 * 1.0) = 0.45335`.
- **Conservative DSCR**: `9,450,000 / 7,200,000 = 1.3125x` (< 1.35x threshold).
- **Policy `POL_CREDIT_04`**: `dscr_verified >= 1.35 and max_conflict_divergence_pct <= 20.0` -> `HARD_VETO` -> `MANUAL_ESCROW_REVIEW`.
- **Missing slot**: `secondary_escrow_bank_statement` (criticality `0.35` out of `1.00` total across 3 required slots -> `E_m = 0.35`, mandatory=`false`).
- **What-If Verified Escrow (`verified_escrow_q3.json`)**: Adds `7,500,000` INR -> total verified inflows `16,950,000` INR:
  - New divergence = `(18,200,000 - 16,950,000) / 18,200,000 * 100 = 6.87%` (<= 20.0%).
  - New DSCR = `16,950,000 / 7,200,000 = 2.3542x` (>= 1.35x).
  - `POL_CREDIT_04` passes, `E_m` drops to `0.0`, conformal set shifts to `["APPROVE"]`, verdict flips to `APPROVE`.

## 2. Clinical Prior Auth & FinTech AML
- **Clinical (`clinical_prior_auth/`)**: Missing mandatory `hepatic_function_panel_30d` triggers `ABSTAIN_MISSING_DATA` with exact clinical remediation text.
- **FinTech AML (`fintech_aml/`)**: Corporate registry country `IN` vs KYC IP geolocation `CY` triggers a categorical conflict (`n_ij = 1.0`) -> `POL_AML_01` `HARD_VETO` -> `MANUAL_ESCROW_REVIEW`.

## 3. Synthetic History & Initial Miscalibration
- Generated deterministically with `np.random.default_rng(SEED=42)`.
- Initial scoring model is fit with weak regularization (`l2_lambda=0.005`) on a small 24-row training split to reflect realistic small-sample overconfidence prior to post-decision feedback.
- In 35% of bad (`y=0`) replay cases, the designated unreliable source (`applicant_bank_pdf` in credit) inflates DSCR by `+0.45`, allowing Beta posterior decay (`beta += 2`) to be observed transparently during the 50-case replay.
