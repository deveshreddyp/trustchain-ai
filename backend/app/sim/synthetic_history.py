from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import numpy as np

from app.config import settings
from app.engine.calibration import calibrated_confidence, compute_q_hat, temperature_scaled_prob
from app.engine.scoring import ScoringModel
from app.schemas import SourceType
from app.storage.state_store import StateStore


@dataclass
class SyntheticSplit:
    domain: str
    feature_names: list[str]
    X_train: np.ndarray
    y_train: np.ndarray
    X_cal: np.ndarray
    y_cal: np.ndarray
    X_eval: np.ndarray
    y_eval: np.ndarray
    replay_cases: list[dict[str, Any]]
    unreliable_source_id: str
    unreliable_source_type: SourceType


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def _sample_domain_features(
    domain: str, n: int, rng: np.random.Generator
) -> tuple[list[str], np.ndarray, np.ndarray, str, SourceType]:
    """Generate realistic seeded features and ground-truth labels y from a hidden true logistic model."""
    if domain == "b2b_credit_underwriting":
        names = ["divergence_pct", "dscr_verified", "bureau_score_norm", "litigation_flag"]
        div = rng.uniform(0.0, 55.0, size=n)
        dscr = rng.normal(1.65, 0.55, size=n).clip(0.4, 3.5)
        bureau = rng.uniform(0.35, 0.95, size=n)
        lit = (rng.uniform(0.0, 1.0, size=n) < 0.15).astype(float)
        X = np.column_stack([div, dscr, bureau, lit])
        # Hidden true logit (moderate noise so true probabilities are well-spread)
        true_z = -2.2 - 0.085 * div + 1.65 * dscr + 2.1 * bureau - 2.0 * lit
        y = (rng.uniform(0.0, 1.0, size=n) < _sigmoid(true_z)).astype(int)
        return names, X, y, "applicant_bank_pdf", SourceType.UPLOADED_PDF

    if domain == "clinical_prior_auth":
        names = ["lesion_burden_norm", "ecog_eligibility", "prior_therapy_score", "lab_recency_ok"]
        lesion = rng.uniform(0.2, 1.0, size=n)
        ecog = (rng.uniform(0.0, 1.0, size=n) < 0.80).astype(float)
        prior = (rng.uniform(0.0, 1.0, size=n) < 0.78).astype(float)
        rec = (rng.uniform(0.0, 1.0, size=n) < 0.82).astype(float)
        X = np.column_stack([lesion, ecog, prior, rec])
        true_z = -2.4 + 1.2 * lesion + 1.8 * ecog + 1.7 * prior + 1.4 * rec
        y = (rng.uniform(0.0, 1.0, size=n) < _sigmoid(true_z)).astype(int)
        return names, X, y, "external_consult_pdf", SourceType.UPLOADED_PDF

    # fintech_aml_payout
    names = ["geo_registry_match", "payout_size_norm", "velocity_risk_score", "sanctions_clear_score"]
    geo = (rng.uniform(0.0, 1.0, size=n) < 0.75).astype(float)
    size = rng.uniform(0.05, 1.0, size=n)
    vel = rng.uniform(0.0, 1.0, size=n)
    sanc = rng.uniform(0.55, 1.0, size=n)
    X = np.column_stack([geo, size, vel, sanc])
    true_z = -2.6 + 2.2 * geo - 0.9 * size - 1.5 * vel + 3.2 * sanc
    y = (rng.uniform(0.0, 1.0, size=n) < _sigmoid(true_z)).astype(int)
    return names, X, y, "kyc_device_telemetry", SourceType.PAYMENT_LOG


def generate_synthetic_splits(
    domain: str, seed: int = settings.SEED, n_replay: int = 50
) -> SyntheticSplit:
    """
    Produce seeded train / calibration / fixed held-out eval / 50-case replay splits.
    To create realistic initial over-confidence (documented in docs/fixture_notes.md),
    the initial scoring model is fit with weak L2 regularization on a small, cleaner train slice
    (higher separation -> sharper logits -> T=1.0 is initially over-confident; refitting T softens it).
    """
    domain_offset = {"b2b_credit_underwriting": 0, "clinical_prior_auth": 100, "fintech_aml_payout": 200}.get(domain, 300)
    rng = np.random.default_rng(seed + domain_offset)

    # Small train set (45 rows) + calibration (60) + fixed held-out eval (200) + replay (n_replay)
    n_train, n_cal, n_eval = 24, 60, 200
    total = n_train + n_cal + n_eval + n_replay
    names, X_all, y_all, bad_src_id, bad_src_type = _sample_domain_features(domain, total, rng)

    X_train, y_train = X_all[:n_train], y_all[:n_train]
    X_cal, y_cal = X_all[n_train : n_train + n_cal], y_all[n_train : n_train + n_cal]
    X_eval, y_eval = (
        X_all[n_train + n_cal : n_train + n_cal + n_eval],
        y_all[n_train + n_cal : n_train + n_cal + n_eval],
    )
    X_rep, y_rep = X_all[n_train + n_cal + n_eval :], y_all[n_train + n_cal + n_eval :]

    # Build replay cases; in 30% of bad cases (y==0), the unreliable source inflates values / misleads
    replay_cases: list[dict[str, Any]] = []
    for i in range(len(X_rep)):
        feats = {names[j]: round(float(X_rep[i, j]), 4) for j in range(len(names))}
        y_val = int(y_rep[i])
        misleading = (y_val == 0) and (float(rng.uniform()) < 0.35)
        if misleading and domain == "b2b_credit_underwriting":
            # Unreliable PDF under-reports divergence / inflates DSCR
            feats["dscr_verified"] = round(feats["dscr_verified"] + 0.45, 4)
        replay_cases.append(
            {
                "case_index": i + 1,
                "features": feats,
                "ground_truth_label": y_val,
                "verified_sources": {
                    bad_src_id: not misleading,
                    "gst_portal_api" if domain == "b2b_credit_underwriting" else "primary_gov_api": True,
                },
                "misleading_injected": misleading,
            }
        )

    return SyntheticSplit(
        domain=domain,
        feature_names=names,
        X_train=X_train,
        y_train=y_train,
        X_cal=X_cal,
        y_cal=y_cal,
        X_eval=X_eval,
        y_eval=y_eval,
        replay_cases=replay_cases,
        unreliable_source_id=bad_src_id,
        unreliable_source_type=bad_src_type,
    )


def bootstrap_domain_models(store: StateStore, seed: int = settings.SEED) -> dict[str, ScoringModel]:
    """Fit and persist initial ScoringModels for all 3 domains and initialize conformal cold-start q_hat."""
    models: dict[str, ScoringModel] = {}
    for domain in ("b2b_credit_underwriting", "clinical_prior_auth", "fintech_aml_payout"):
        split = generate_synthetic_splits(domain, seed=seed)
        # Fit with small L2 (0.05) on small 45-row train split -> genuine initial over-confidence
        # (documented openly in docs/fixture_notes.md)
        model = ScoringModel.fit(domain, split.feature_names, split.X_train, split.y_train, l2_lambda=0.005)
        model.save(store)
        models[domain] = model
        # Ensure unreliable source exists in state store
        store.get_or_create_source(split.unreliable_source_id, split.unreliable_source_type)

    # Initialize cold-start conformal q_hat from hero domain calibration split
    hero_split = generate_synthetic_splits("b2b_credit_underwriting", seed=seed)
    hero_model = models["b2b_credit_underwriting"]
    cal_scores: list[float] = []
    for i in range(len(hero_split.X_cal)):
        fdict = {hero_split.feature_names[j]: float(hero_split.X_cal[i, j]) for j in range(len(hero_split.feature_names))}
        z, _, _ = hero_model.logit(fdict)
        p = temperature_scaled_prob(z, 1.0)
        c = calibrated_confidence(p, 0.85, 0.0, 0.0)
        y_i = int(hero_split.y_cal[i])
        s = (1.0 - c) if y_i == 1 else c
        cal_scores.append(s)

    q_hat_init = compute_q_hat(cal_scores, settings.ALPHA_TARGET)
    store.set_calibration_state(temperature=1.0, alpha_t=settings.ALPHA_TARGET, q_hat=q_hat_init, cold_start=True)
    return models
