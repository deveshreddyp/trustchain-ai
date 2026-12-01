from __future__ import annotations

import numpy as np
from scipy.optimize import minimize

from app.storage.state_store import StateStore


class ScoringModel:
    """Deterministic L2-regularized logistic scoring model (M6): z = b0 + sum_i beta_i * f_i."""

    def __init__(
        self,
        domain: str,
        b0: float,
        beta: dict[str, float],
        feature_means: dict[str, float],
    ) -> None:
        self.domain = domain
        self.b0 = float(b0)
        self.beta = {k: float(v) for k, v in beta.items()}
        self.feature_means = {k: float(v) for k, v in feature_means.items()}

    def logit(self, features: dict[str, float | None]) -> tuple[float, dict[str, float], list[str]]:
        """Compute raw logit z, returning (z, imputed_features, imputed_keys)."""
        imputed: dict[str, float] = {}
        imputed_keys: list[str] = []
        z = self.b0
        for fname, weight in self.beta.items():
            raw = features.get(fname)
            if raw is None:
                val = self.feature_means.get(fname, 0.0)
                imputed_keys.append(fname)
            else:
                val = float(raw)
            imputed[fname] = val
            z += weight * val
        return float(z), imputed, imputed_keys

    @classmethod
    def fit(
        cls,
        domain: str,
        feature_names: list[str],
        X: np.ndarray,
        y: np.ndarray,
        l2_lambda: float = 1.0,
    ) -> "ScoringModel":
        n, d = X.shape
        means = np.mean(X, axis=0)
        stds = np.std(X, axis=0)
        stds = np.where(stds < 1e-6, 1.0, stds)
        Xs = (X - means) / stds

        def loss_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
            b0 = params[0]
            w = params[1:]
            z = np.clip(b0 + Xs @ w, -30.0, 30.0)
            p = 1.0 / (1.0 + np.exp(-z))
            eps = 1e-12
            nll = -np.mean(y * np.log(p + eps) + (1.0 - y) * np.log(1.0 - p + eps))
            reg = 0.5 * (l2_lambda / max(n, 1)) * float(np.sum(w * w))
            err = (p - y) / max(n, 1)
            grad_b0 = float(np.sum(err))
            grad_w = Xs.T @ err + (l2_lambda / max(n, 1)) * w
            return float(nll + reg), np.concatenate([[grad_b0], grad_w])

        res = minimize(
            loss_and_grad,
            np.zeros(d + 1, dtype=float),
            jac=True,
            method="L-BFGS-B",
        )
        b0_s = float(res.x[0])
        w_s = res.x[1:]
        # Un-standardize back to raw feature space so z = b0 + sum(beta_i * f_i)
        beta_raw = w_s / stds
        b0_raw = b0_s - float(np.sum(beta_raw * means))

        return cls(
            domain=domain,
            b0=b0_raw,
            beta={name: float(beta_raw[i]) for i, name in enumerate(feature_names)},
            feature_means={name: float(means[i]) for i, name in enumerate(feature_names)},
        )

    def save(self, store: StateStore) -> None:
        store.save_scoring_model(self.domain, self.b0, self.beta, self.feature_means)

    @classmethod
    def load(cls, domain: str, store: StateStore) -> "ScoringModel | None":
        loaded = store.load_scoring_model(domain)
        if loaded is None:
            return None
        b0, beta, means = loaded
        return cls(domain=domain, b0=b0, beta=beta, feature_means=means)
