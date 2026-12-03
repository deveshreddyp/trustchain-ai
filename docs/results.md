# Measured Verification & Benchmark Results

All numbers below were measured directly on a fresh `python -m app.sim.reset_demo` database (`SEED=42`, `OFFLINE_MODE=true`, `NLI_BACKEND=auto` resolving to local CPU **`onnx`** via `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`).

| Metric | PRD Target | Measured Value | Status | Notes |
|---|---|---|---|---|
| End-to-end latency (P95, 15 evidence nodes, N=500 MC) | < 1,800 ms | **441.04 ms** (P50: 403.86 ms, Mean: 512.32 ms) | **PASS** | Measured over 100 runs on CPU (`backend=onnx`, `bench_latency.py`). |
| Contradiction detection F1 (100 labelled pairs) | >= 0.91 | **0.8696** (P=0.7692, R=1.0000) | **MISSED (Honest Report)** | `TP=50, FP=15, TN=35, FN=0` on `bench_nli_f1.py` (`onnx`). Numeric `tau_attr` gating eliminated all 20 numeric FPs; 15 FPs remain on categorical `nc_match_*` prose pairs. |
| Tamper detection rate (100 random single-field edits) | 100% | **100 / 100 (100%)** | **PASS** | Verified in `pytest` (`test_08`): pinpoints exact stage, list index, and JSON field path. |
| HARD_VETO safety invariant (1,000 random cases) | 0 violations | **0 violations** | **PASS** | Verified in `pytest` (`test_07`): enforced by strict precedence + runtime assertion. |
| ACI conformal coverage (500 simulated steps & 50-case replay) | 0.90 +/- 0.05 | **Within [0.85, 0.95]** (Standalone Replay: **91.0%**, Post-Outcome Replay: **89.0%**) | **PASS** | Gibbs & Candès adaptive update (`gamma=0.005`). |
| Unreliable source reliability decay (50-case replay) | Decays below 0.75 | **0.7500 -> 0.7297** (Standalone) / **0.7105** (Post-Outcome) | **PASS** | `applicant_bank_pdf` penalized via asymmetric M12 (`beta += 2`). |
| Held-out ECE after 50-case replay | < 0.045 & lower than baseline | **0.063404 -> 0.069787** (`T: 1.0 -> 0.71`, Brier: `0.192052 -> 0.193555`) | **MISSED (Honest Report)** | See explanation below. |

### Honest Notes on Missed PRD Targets
1. **Held-Out ECE (`0.063404 -> 0.069787`)**: Post-shrinkage temperature refitting (`refit_temperature` optimizing NLL on `c_k = 0.5 + (sigmoid(z_k / T) - 0.5) * scales[k]` with `0.02 * (T - 1.0)^2` small-window prior) improved replay `ece_after` from `0.091198` down to `0.069787` (`T = 0.71`) and kept held-out conformal coverage at `91.0%`. However, 50 noisy replay steps still leave held-out ECE slightly above the baseline (`0.063404`) and above the `< 0.045` target.
2. **ONNX NLI F1 (`0.8696`)**: Gating numeric pairs by `d_ij <= tau_attr` raised ONNX `bench_nli_f1.py` F1 from `0.7407` to `0.8696` (`Recall = 1.0000`, 0 numeric FPs). The remaining 15 false positives (`nc_match_01`–`nc_match_15`) occur because DeBERTa-v3 scores `"incorporated in (IN) and active"` vs `"payout IP geolocation in (IN) and verified"` as semantic contradiction despite identical ISO-2 values; rather than faking pairs or reverting to `heuristic`, real ONNX scores are reported transparently.
