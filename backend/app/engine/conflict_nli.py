from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import settings
from app.engine.domain_pack import DomainPack
from app.schemas import (
    ConflictRecord,
    ConflictSeverity,
    EvidenceClaim,
    ResolutionStrategy,
)

NEGATION_PAIRS = [
    ("approved", "rejected"),
    ("valid", "invalid"),
    ("active", "inactive"),
    ("active", "default"),
    ("normal", "abnormal"),
    ("normal", "elevated"),
    ("clear", "match"),
    ("clean", "alert"),
    ("passed", "failed"),
    ("zero", "active"),
    ("compliant", "non-compliant"),
    ("low", "high"),
    ("verified", "unverified"),
    ("present", "absent"),
]


class NLIScorer:
    """NLI contradiction scorer with ONNX -> Transformers -> Heuristic fallback."""

    def __init__(self, requested_backend: str = "auto") -> None:
        self.backend = "heuristic"
        self._model: Any = None
        self._tokenizer: Any = None
        self._init_backend(requested_backend)

    def _init_backend(self, requested: str) -> None:
        if requested == "heuristic":
            self.backend = "heuristic"
            return

        if requested in ("auto", "onnx"):
            try:
                from optimum.onnxruntime import ORTModelForSequenceClassification  # type: ignore
                from transformers import AutoTokenizer  # type: ignore

                local_onnx_dir = Path(settings.MODELS_DIR) / "deberta-v3-onnx"
                if local_onnx_dir.exists() and any(local_onnx_dir.glob("*.onnx")):
                    self._tokenizer = AutoTokenizer.from_pretrained(
                        str(local_onnx_dir), local_files_only=True
                    )
                    self._model = ORTModelForSequenceClassification.from_pretrained(
                        str(local_onnx_dir), local_files_only=True
                    )
                    self.backend = "onnx"
                    return

                if not settings.OFFLINE_MODE or requested == "onnx":
                    self._tokenizer = AutoTokenizer.from_pretrained(
                        settings.NLI_MODEL_ID,
                        cache_dir=settings.MODELS_DIR,
                        local_files_only=settings.OFFLINE_MODE,
                    )
                    self._model = ORTModelForSequenceClassification.from_pretrained(
                        settings.NLI_MODEL_ID,
                        export=True,
                        cache_dir=settings.MODELS_DIR,
                        local_files_only=settings.OFFLINE_MODE,
                    )
                    self.backend = "onnx"
                    return
            except Exception:
                pass

        if requested in ("auto", "transformers") and (not settings.OFFLINE_MODE or requested == "transformers"):
            try:
                from transformers import AutoModelForSequenceClassification, AutoTokenizer  # type: ignore

                self._tokenizer = AutoTokenizer.from_pretrained(
                    settings.NLI_MODEL_ID,
                    cache_dir=settings.MODELS_DIR,
                    local_files_only=settings.OFFLINE_MODE,
                )
                self._model = AutoModelForSequenceClassification.from_pretrained(
                    settings.NLI_MODEL_ID,
                    cache_dir=settings.MODELS_DIR,
                    local_files_only=settings.OFFLINE_MODE,
                )
                self.backend = "transformers"
                return
            except Exception:
                pass

        self.backend = "heuristic"

    @staticmethod
    def _heuristic_contradiction(text_a: str, text_b: str) -> float:
        a = text_a.lower()
        b = text_b.lower()
        # Explicit negation marker asymmetry
        neg_words = ("not ", "no ", "never ", "contradict", "mismatch", "denied", "failed", "default", "revoked", "missing")
        a_neg = any(w in a for w in neg_words)
        b_neg = any(w in b for w in neg_words)

        score = 0.05
        # Check antonym pairs
        for w1, w2 in NEGATION_PAIRS:
            if (w1 in a and w2 in b) or (w2 in a and w1 in b):
                score = max(score, 0.86)

        # Check explicit numeric mismatch in text if same unit/keyword
        nums_a = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", a)]
        nums_b = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", b)]
        if nums_a and nums_b:
            va, vb = max(nums_a), max(nums_b)
            if va != vb and max(abs(va), abs(vb)) > 0:
                div = abs(va - vb) / max(abs(va), abs(vb), 1e-6) * 100.0
                if div > 20.0:
                    score = max(score, min(0.95, 0.55 + div / 100.0))

        # Check country/ISO-2 code conflict in parentheses e.g. (IN) vs (CY)
        codes_a = set(re.findall(r"\(([A-Z]{2})\)", text_a))
        codes_b = set(re.findall(r"\(([A-Z]{2})\)", text_b))
        if codes_a and codes_b and codes_a.isdisjoint(codes_b):
            score = max(score, 0.92)

        if a_neg != b_neg:
            # Only boost if they share meaningful tokens
            toks_a = set(re.findall(r"[a-z]{4,}", a))
            toks_b = set(re.findall(r"[a-z]{4,}", b))
            if len(toks_a & toks_b) >= 2:
                score = max(score, 0.78)

        return round(min(1.0, score), 4)

    def _model_score_batch(self, pairs: list[tuple[str, str]]) -> list[float]:
        import numpy as np

        inputs = self._tokenizer(
            [p[0] for p in pairs],
            [p[1] for p in pairs],
            padding=True,
            truncation=True,
            max_length=256,
            return_tensors="np" if self.backend == "onnx" else "pt",
        )
        outputs = self._model(**inputs)
        logits = outputs.logits
        if hasattr(logits, "detach"):
            logits = logits.detach().cpu().numpy()
        # Softmax
        exp_l = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
        probs = exp_l / np.sum(exp_l, axis=-1, keepdims=True)
        # MoritzLaurer DeBERTa-v3 MNLI label order: 0=entailment, 1=neutral, 2=contradiction
        id2label = getattr(self._model.config, "id2label", {2: "contradiction"})
        contra_idx = 2
        for k, v in id2label.items():
            if "contra" in str(v).lower():
                contra_idx = int(k)
                break
        return [float(p[contra_idx]) for p in probs]

    @lru_cache(maxsize=4096)
    def _cached_pair(self, hash_a: str, hash_b: str, text_a: str, text_b: str) -> float:
        if self.backend == "heuristic" or self._model is None:
            return max(
                self._heuristic_contradiction(text_a, text_b),
                self._heuristic_contradiction(text_b, text_a),
            )
        scores = self._model_score_batch([(text_a, text_b), (text_b, text_a)])
        return max(scores)

    def score_pair(self, text_a: str, text_b: str) -> float:
        ha = hashlib.sha256(text_a.encode("utf-8")).hexdigest()[:16]
        hb = hashlib.sha256(text_b.encode("utf-8")).hexdigest()[:16]
        if ha > hb:
            ha, hb, text_a, text_b = hb, ha, text_b, text_a
        return self._cached_pair(ha, hb, text_a, text_b)


_DEFAULT_SCORER: NLIScorer | None = None


def get_nli_scorer() -> NLIScorer:
    global _DEFAULT_SCORER
    if _DEFAULT_SCORER is None:
        _DEFAULT_SCORER = NLIScorer(settings.NLI_BACKEND)
    return _DEFAULT_SCORER


def compute_divergence(
    val_a: float | str | None,
    val_b: float | str | None,
    attr_type: str,
    tau_attr: float,
) -> tuple[float | None, float]:
    """Implement M2: numeric & categorical divergence."""
    if val_a is None or val_b is None:
        return None, 0.0
    if attr_type == "categorical" or isinstance(val_a, str) or isinstance(val_b, str):
        n_ij = 1.0 if str(val_a).strip().upper() != str(val_b).strip().upper() else 0.0
        return None, n_ij
    va, vb = float(val_a), float(val_b)
    denom = max(abs(va), abs(vb), 1e-6)
    d_ij = abs(va - vb) / denom * 100.0
    n_ij = min(1.0, d_ij / max(tau_attr, 1e-6))
    return round(d_ij, 6), round(n_ij, 6)


def detect_conflicts(
    claims: list[EvidenceClaim],
    pack: DomainPack,
    scorer: NLIScorer | None = None,
    skip_nli: bool = False,
) -> tuple[list[ConflictRecord], float, dict[str, float | str | None]]:
    """
    Detect conflicts across same-attribute/reconciled + same-scope claim pairs (M2, M3, M4).
    Returns: (conflicts, aleatoric_penalty P_c, resolved_attribute_values).
    """
    nli = scorer or get_nli_scorer()
    conflicts: list[ConflictRecord] = []
    resolved_values: dict[str, float | str | None] = {}
    penalty_sum = 0.0

    # Group claims by (reconciliation_key, frozen_scope)
    groups: dict[tuple[str, tuple[tuple[str, str], ...]], list[EvidenceClaim]] = {}
    for cl in claims:
        rkey = pack.reconciliation_key(cl.attribute_key)
        if not rkey:
            continue
        scope_key = tuple(sorted((k, str(v)) for k, v in cl.scope.items()))
        groups.setdefault((rkey, scope_key), []).append(cl)

    conflict_idx = 0
    for (rkey, _scope), grp in groups.items():
        if len(grp) < 2:
            continue
        attr_spec = pack.get_attribute(rkey)
        tau = attr_spec.tau_attr if attr_spec else 20.0
        attr_type = attr_spec.type if attr_spec else "numeric"
        strategy = attr_spec.resolution if attr_spec else ResolutionStrategy.HIGHER_RELIABILITY_WINS

        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                ca, cb = grp[i], grp[j]
                d_ij, n_ij = compute_divergence(ca.extracted_value, cb.extracted_value, attr_type, tau)
                p_nli = 0.0 if skip_nli else nli.score_pair(ca.claim, cb.claim)
                if attr_type == "numeric" and d_ij is not None and d_ij <= tau:
                    c_ij = n_ij
                else:
                    c_ij = max(p_nli, n_ij)

                if c_ij > 0.60:
                    conflict_idx += 1
                    severity = ConflictSeverity.HIGH if c_ij > 0.80 else ConflictSeverity.MEDIUM
                    wi = ca.source_provenance.reliability_weight
                    wj = cb.source_provenance.reliability_weight
                    penalty_sum += wi * wj * c_ij

                    # Resolution strategy
                    resolved: float | str | None = None
                    if strategy == ResolutionStrategy.CONSERVATIVE_LOWER_BOUND:
                        if isinstance(ca.extracted_value, (int, float)) and isinstance(
                            cb.extracted_value, (int, float)
                        ):
                            resolved = min(float(ca.extracted_value), float(cb.extracted_value))
                    elif strategy == ResolutionStrategy.HIGHER_RELIABILITY_WINS:
                        resolved = ca.extracted_value if wi >= wj else cb.extracted_value
                    elif strategy == ResolutionStrategy.ESCALATE:
                        resolved = None

                    rec = ConflictRecord(
                        conflict_id=f"conf_{conflict_idx:03d}",
                        node_a=ca.evidence_id,
                        node_b=cb.evidence_id,
                        attribute_key=rkey,
                        nli_contradiction_prob=round(p_nli, 6),
                        numeric_divergence_pct=round(d_ij, 2) if d_ij is not None else None,
                        contradiction_score=round(c_ij, 6),
                        severity=severity,
                        resolution_strategy=strategy,
                        resolved_value=resolved,
                    )
                    conflicts.append(rec)
                    # Record resolved value for both the reconciled key and individual keys
                    resolved_values[rkey] = resolved
                    if ca.attribute_key:
                        resolved_values[ca.attribute_key] = resolved
                    if cb.attribute_key:
                        resolved_values[cb.attribute_key] = resolved

    # M4: P_c = 1 - exp(-0.85 * sum(w_i * w_j * c_ij))
    p_c = 1.0 - math.exp(-0.85 * penalty_sum)
    return conflicts, round(p_c, 6), resolved_values
