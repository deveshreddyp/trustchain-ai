from __future__ import annotations

import math
from typing import Any, Literal
import numpy as np

from app.config import settings


def sigmoid(x: float) -> float:
    x = max(-30.0, min(30.0, float(x)))
    return 1.0 / (1.0 + math.exp(-x))


def temperature_scaled_prob(z: float, T: float) -> float:
    """M7: p = sigmoid(z / T)."""
    return sigmoid(z / max(float(T), 1e-6))


def calibrated_confidence(
    p: float, mean_source_reliability: float, p_c: float, e_m: float
) -> float:
    """M8: shrink toward 0.5, NOT toward 0."""
    c = 0.5 + (p - 0.5) * mean_source_reliability * (1.0 - p_c) * (1.0 - e_m)
    return max(0.0, min(1.0, float(c)))


def compute_q_hat(nonconformity_scores: list[float], alpha_t: float) -> float:
    """M9: empirical quantile at ceil((n+1)(1-alpha_t))/n."""
    n = len(nonconformity_scores)
    if n == 0:
        return 0.5
    sorted_s = sorted(float(s) for s in nonconformity_scores)
    rank = math.ceil((n + 1) * (1.0 - alpha_t))
    idx = max(0, min(n - 1, rank - 1))
    return float(sorted_s[idx])


def conformal_set(c: float, q_hat: float) -> list[Literal["APPROVE", "REJECT"]]:
    """M9: binary label conformal set over {APPROVE, REJECT}."""
    out: list[Literal["APPROVE", "REJECT"]] = []
    if (1.0 - c) <= q_hat + 1e-12:
        out.append("APPROVE")
    if c <= q_hat + 1e-12:
        out.append("REJECT")
    return out


def aci_update(
    alpha_t: float,
    err_t: int,
    alpha_target: float = settings.ALPHA_TARGET,
    gamma: float = 0.005,
) -> float:
    """M10: Gibbs & Candes Adaptive Conformal Inference update."""
    nxt = alpha_t + gamma * (alpha_target - float(err_t))
    return float(max(0.01, min(0.50, nxt)))


def refit_temperature(
    z_values: list[float],
    y_values: list[int],
    current_T: float,
    scales: list[float] | None = None,
) -> float:
    """M11: Grid-search NLL minimization over [0.5, 3.0] step 0.01 when N >= 20."""
    n = len(z_values)
    if n < 20:
        return float(current_T)
    z = np.asarray(z_values, dtype=float)
    y = np.asarray(y_values, dtype=float)
    s = np.asarray(scales, dtype=float) if scales is not None else None
    grid = np.round(np.arange(0.50, 3.005, 0.01), 2)
    eps = 1e-12
    prior_weight = 0.02 if n < 100 else 0.0
    best_T = float(current_T)
    best_nll = float("inf")
    for T in grid:
        logits = np.clip(z / T, -30.0, 30.0)
        p = 1.0 / (1.0 + np.exp(-logits))
        if s is not None:
            c = np.clip(0.5 + (p - 0.5) * s, 1e-6, 1.0 - 1e-6)
            nll = -float(np.mean(y * np.log(c) + (1.0 - y) * np.log(1.0 - c)))
        else:
            nll = -float(np.mean(y * np.log(p + eps) + (1.0 - y) * np.log(1.0 - p + eps)))
        loss = nll + prior_weight * ((float(T) - 1.0) ** 2)
        if loss < best_nll:
            best_nll = loss
            best_T = float(T)
    return round(best_T, 2)


def compute_brier(probs: list[float], labels: list[int]) -> float:
    """M13: Brier score."""
    if not probs:
        return 0.0
    p = np.asarray(probs, dtype=float)
    y = np.asarray(labels, dtype=float)
    return float(np.mean((p - y) ** 2))


def compute_ece(probs: list[float], labels: list[int], n_bins: int = 10) -> tuple[float, list[dict[str, Any]]]:
    """M13: 10 equal-width bins Expected Calibration Error + reliability diagram bins."""
    if not probs:
        return 0.0, []
    p = np.asarray(probs, dtype=float)
    y = np.asarray(labels, dtype=float)
    N = len(p)
    ece = 0.0
    bins_out: list[dict[str, Any]] = []
    for b in range(n_bins):
        lo = b / n_bins
        hi = (b + 1) / n_bins
        if b == n_bins - 1:
            mask = (p >= lo) & (p <= hi)
        else:
            mask = (p >= lo) & (p < hi)
        cnt = int(np.sum(mask))
        if cnt > 0:
            mean_c = float(np.mean(p[mask]))
            mean_y = float(np.mean(y[mask]))
            ece += (cnt / N) * abs(mean_y - mean_c)
        else:
            mean_c = (lo + hi) / 2.0
            mean_y = 0.0
        bins_out.append(
            {
                "bin": f"{lo:.1f}-{hi:.1f}",
                "midpoint": round((lo + hi) / 2.0, 2),
                "count": cnt,
                "mean_confidence": round(mean_c, 4),
                "empirical_accuracy": round(mean_y, 4),
            }
        )
    return round(float(ece), 6), bins_out
