from __future__ import annotations

from typing import Any, Callable
import numpy as np

from app.config import settings
from app.engine.calibration import (
    aci_update,
    calibrated_confidence,
    compute_brier,
    compute_ece,
    compute_q_hat,
    conformal_set,
    refit_temperature,
    temperature_scaled_prob,
)
from app.engine.scoring import ScoringModel
from app.sim.synthetic_history import generate_synthetic_splits
from app.storage.state_store import StateStore


def _eval_on_held_out(
    model: ScoringModel,
    feature_names: list[str],
    X_eval: np.ndarray,
    y_eval: np.ndarray,
    T: float,
    q_hat: float,
    mean_rel: float = 0.86,
) -> tuple[float, float, float, list[dict[str, Any]]]:
    """Compute ECE, Brier, and empirical conformal coverage on the FIXED held-out eval split."""
    probs: list[float] = []
    labels: list[int] = []
    covered = 0
    for i in range(len(X_eval)):
        fdict = {feature_names[j]: float(X_eval[i, j]) for j in range(len(feature_names))}
        z, _, _ = model.logit(fdict)
        p = temperature_scaled_prob(z, T)
        c = calibrated_confidence(p, mean_rel, 0.0, 0.0)
        cset = conformal_set(c, q_hat)
        y_i = int(y_eval[i])
        lbl = "APPROVE" if y_i == 1 else "REJECT"
        if lbl in cset:
            covered += 1
        probs.append(c)
        labels.append(y_i)

    ece, bins = compute_ece(probs, labels, n_bins=10)
    brier = compute_brier(probs, labels)
    cov = covered / max(len(X_eval), 1)
    return round(ece, 6), round(brier, 6), round(cov, 4), bins


def run_replay(
    store: StateStore,
    domain: str = "b2b_credit_underwriting",
    n: int = 50,
    seed: int = settings.SEED,
    on_step: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """
    Replay n synthetic outcomes, updating Beta source trust, temperature T, and ACI alpha_t,
    while measuring ECE/Brier/coverage on the FIXED held-out evaluation split at every step.
    """
    split = generate_synthetic_splits(domain, seed=seed, n_replay=n)
    model = ScoringModel.load(domain, store)
    if model is None:
        model = ScoringModel.fit(domain, split.feature_names, split.X_train, split.y_train, l2_lambda=0.005)
        model.save(store)

    # Ensure sources exist
    store.get_or_create_source(split.unreliable_source_id, split.unreliable_source_type)
    gov_id = "gst_portal_api" if domain == "b2b_credit_underwriting" else "primary_gov_api"
    from app.schemas import SourceType
    store.get_or_create_source(gov_id, SourceType.GOVERNMENT_API)

    cal_state = store.get_calibration_state(domain=domain)
    T = cal_state["temperature"]
    alpha_t = cal_state["alpha_t"]
    q_hat = cal_state["q_hat"]

    # Baseline metrics before replay (step 0)
    ece_0, brier_0, cov_0, bins_0 = _eval_on_held_out(
        model, split.feature_names, split.X_eval, split.y_eval, T, q_hat
    )
    store.append_metrics_snapshot(ece_0, brier_0, cov_0, T, alpha_t, domain=domain)

    steps: list[dict[str, Any]] = []
    for idx, case in enumerate(split.replay_cases[:n], start=1):
        # Current source reliabilities
        _, _, r_bad = store.get_or_create_source(split.unreliable_source_id, split.unreliable_source_type)
        _, _, r_gov = store.get_or_create_source(gov_id, SourceType.GOVERNMENT_API)
        mean_rel = 0.5 * (r_bad + r_gov)

        z, _, _ = model.logit(case["features"])
        p = temperature_scaled_prob(z, T)
        c = calibrated_confidence(p, mean_rel, 0.0, 0.0)
        cset = conformal_set(c, q_hat)

        y = int(case["ground_truth_label"])
        true_lbl = "APPROVE" if y == 1 else "REJECT"
        err_t = 0 if true_lbl in cset else 1
        nonconf = (1.0 - c) if y == 1 else c

        # Append to calibration sliding window
        seq = store.append_calibration_sample(
            trace_id=f"sim_{domain}_{idx:03d}",
            z=z,
            c=c,
            y=y,
            set_issued=list(cset),
            nonconformity=nonconf,
            scale=mean_rel,
            domain=domain,
        )

        # Update source Betas (M12)
        src_updates = []
        for sid, ok in case["verified_sources"].items():
            upd = store.update_source_beta(sid, accurate=bool(ok), at_seq=seq)
            src_updates.append(upd)

        # Refit temperature (M11) & ACI alpha_t (M10) & q_hat (M9)
        window = store.get_calibration_window(limit=settings.CONFORMAL_WINDOW, domain=domain)
        T = refit_temperature(
            [w["z"] for w in window],
            [w["y"] for w in window],
            T,
            scales=[w["scale"] for w in window],
        )
        alpha_t = aci_update(alpha_t, err_t, alpha_target=settings.ALPHA_TARGET)
        if len(window) >= 20:
            q_hat = compute_q_hat([w["nonconformity"] for w in window], alpha_t)
            cold_start = False
        else:
            cold_start = True
        store.set_calibration_state(T, alpha_t, q_hat, cold_start, domain=domain)

        # Evaluate on FIXED held-out set
        ece_k, brier_k, cov_k, bins_k = _eval_on_held_out(
            model, split.feature_names, split.X_eval, split.y_eval, T, q_hat, mean_rel=0.86
        )
        store.append_metrics_snapshot(ece_k, brier_k, cov_k, T, alpha_t, domain=domain)

        _, _, r_bad_after = store.get_or_create_source(split.unreliable_source_id, split.unreliable_source_type)
        step_payload = {
            "step": idx,
            "total": n,
            "domain": domain,
            "ece": ece_k,
            "brier": brier_k,
            "coverage": cov_k,
            "temperature": T,
            "alpha_t": round(alpha_t, 4),
            "q_hat": round(q_hat, 4),
            "unreliable_source_id": split.unreliable_source_id,
            "unreliable_source_reliability": round(r_bad_after, 4),
            "reliability_bins": bins_k,
        }
        steps.append(step_payload)
        if on_step is not None:
            on_step(step_payload)

    return {
        "domain": domain,
        "n_steps": len(steps),
        "ece_before": ece_0,
        "ece_after": steps[-1]["ece"] if steps else ece_0,
        "brier_before": brier_0,
        "brier_after": steps[-1]["brier"] if steps else brier_0,
        "coverage_after": steps[-1]["coverage"] if steps else cov_0,
        "temperature_after": T,
        "unreliable_source_id": split.unreliable_source_id,
        "unreliable_source_reliability_after": steps[-1]["unreliable_source_reliability"] if steps else 0.75,
        "reliability_bins_before": bins_0,
        "reliability_bins_after": steps[-1]["reliability_bins"] if steps else bins_0,
        "steps": steps,
    }
