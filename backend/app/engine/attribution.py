from __future__ import annotations

from typing import Any

from app.engine.scoring import ScoringModel
from app.schemas import (
    ConflictSeverity,
    DecisionTrace,
    ErrorAttribution,
    ErrorMode,
    PolicyStatus,
    ReasoningHop,
    Verdict,
    WaterfallItem,
)


def compute_shap_attribution(
    scoring_model: ScoringModel,
    hops: list[ReasoningHop],
    imputed_features: dict[str, float],
) -> tuple[dict[str, float], dict[str, float], dict[str, float], list[WaterfallItem]]:
    """
    M14: Exact Shapley values for linear-in-logit scoring model:
      phi_i = beta_i * (f_i - E[f_i])
    Propagates recursively through reasoning hops to evidence nodes.
    Returns: (feature_phi, hop_phi, evidence_phi, waterfall_items).
    """
    feature_phi: dict[str, float] = {}
    for fname, weight in scoring_model.beta.items():
        val = imputed_features.get(fname, scoring_model.feature_means.get(fname, 0.0))
        mean_val = scoring_model.feature_means.get(fname, 0.0)
        feature_phi[fname] = round(float(weight * (val - mean_val)), 6)

    hop_map = {h.step_id: h for h in hops}
    hop_phi: dict[str, float] = {}
    for h in hops:
        hp = sum(feature_phi.get(f, 0.0) for f in h.output_features.keys())
        hop_phi[h.step_id] = round(float(hp), 6)
        h.shap_contribution = hop_phi[h.step_id]

    evidence_phi: dict[str, float] = {}

    def propagate(node_id: str, amount: float) -> None:
        if node_id in hop_map:
            parents = hop_map[node_id].input_nodes
            if not parents:
                return
            share = amount / len(parents)
            for p in parents:
                propagate(p, share)
        else:
            evidence_phi[node_id] = round(evidence_phi.get(node_id, 0.0) + amount, 6)

    for h in hops:
        propagate(h.step_id, hop_phi[h.step_id])

    waterfall = [
        WaterfallItem(
            node_id=h.step_id,
            label=f"{h.step_id} ({h.operation})",
            phi=hop_phi[h.step_id],
        )
        for h in hops
    ]
    waterfall.sort(key=lambda w: abs(w.phi), reverse=True)
    return feature_phi, hop_phi, evidence_phi, waterfall


def classify_error(
    trace: DecisionTrace,
    ground_truth_label: int,
    verified_sources: dict[str, bool] | None,
    verified_values: dict[str, Any] | None,
    hop_phi: dict[str, float],
    evidence_phi: dict[str, float],
    waterfall: list[WaterfallItem],
) -> ErrorAttribution:
    """Apply ERROR ATTRIBUTION RULES (TRD §4.2) in strict precedence order."""
    c = trace.uncertainty.calibrated_confidence
    pred_pos = 1 if c >= 0.5 else 0
    is_correct = pred_pos == ground_truth_label

    high_conflicts = [cf for cf in trace.conflicting_evidence if cf.severity == ConflictSeverity.HIGH]
    hard_vetoes = [p for p in trace.policy_constraints if p.status == PolicyStatus.HARD_VETO]

    # Case 1: Correct prediction
    if is_correct:
        if (high_conflicts or hard_vetoes) and trace.decision.verdict != Verdict.APPROVE and ground_truth_label == 0:
            if high_conflicts:
                cf = high_conflicts[0]
                node = cf.node_a if abs(evidence_phi.get(cf.node_a, 0.0)) >= abs(evidence_phi.get(cf.node_b, 0.0)) else cf.node_b
            else:
                node = hard_vetoes[0].policy_id
            return ErrorAttribution(
                primary_mode=ErrorMode.SOURCE_DISCREPANCY_CAUGHT,
                attributed_node=node,
                explanation="High-severity conflict or HARD_VETO prevented an erroneous approval on a bad case.",
                waterfall=waterfall,
                evidence_phi=evidence_phi,
            )
        top_node = waterfall[0].node_id if waterfall else None
        return ErrorAttribution(
            primary_mode=ErrorMode.CORRECT_DECISION,
            attributed_node=top_node,
            explanation="Calibrated prediction aligned with post-decision ground truth.",
            waterfall=waterfall,
            evidence_phi=evidence_phi,
        )

    # Case 2: Wrong prediction
    # Wrong direction sign: if y=0 (FP, predicted >=0.5), positive phi pushed wrong way; if y=1 (FN), negative phi pushed wrong way.
    wrong_sign = 1.0 if ground_truth_label == 0 else -1.0

    # (a) Source reliability failure
    misleading_sources = {sid for sid, ok in (verified_sources or {}).items() if not ok}
    ev_by_id = {e.evidence_id: e for e in trace.evidence_used}
    wrong_dir_evs = [
        (eid, phi)
        for eid, phi in evidence_phi.items()
        if phi * wrong_sign > 0 and eid in ev_by_id
    ]
    wrong_dir_evs.sort(key=lambda x: abs(x[1]), reverse=True)
    if wrong_dir_evs:
        top_eid, _ = wrong_dir_evs[0]
        if ev_by_id[top_eid].source_provenance.source_id in misleading_sources:
            return ErrorAttribution(
                primary_mode=ErrorMode.SOURCE_RELIABILITY_FAILURE,
                attributed_node=top_eid,
                explanation=f"Top wrong-direction evidence {top_eid} originated from misleading source {ev_by_id[top_eid].source_provenance.source_id}.",
                waterfall=waterfall,
                evidence_phi=evidence_phi,
            )

    # (b) Conflict misresolution
    if trace.conflicting_evidence and verified_values:
        for cf in trace.conflicting_evidence:
            if cf.attribute_key and cf.attribute_key in verified_values and cf.resolved_value is not None:
                v_true = verified_values[cf.attribute_key]
                if isinstance(v_true, (int, float)) and isinstance(cf.resolved_value, (int, float)):
                    if abs(float(cf.resolved_value) - float(v_true)) / max(abs(float(v_true)), 1e-6) > 0.20:
                        return ErrorAttribution(
                            primary_mode=ErrorMode.CONFLICT_MISRESOLUTION,
                            attributed_node=f"{cf.node_a}<->{cf.node_b}",
                            explanation=f"Conflict {cf.conflict_id} resolved to {cf.resolved_value}, diverging from verified value {v_true}.",
                            waterfall=waterfall,
                            evidence_phi=evidence_phi,
                        )

    # (c) Policy misalignment
    if hard_vetoes and ground_truth_label == 1:
        return ErrorAttribution(
            primary_mode=ErrorMode.POLICY_MISALIGNMENT,
            attributed_node=hard_vetoes[0].policy_id,
            explanation=f"HARD_VETO {hard_vetoes[0].policy_id} blocked a case that turned out approval-worthy (y=1).",
            waterfall=waterfall,
            evidence_phi=evidence_phi,
        )
    if not hard_vetoes and ground_truth_label == 0 and trace.decision.verdict == Verdict.APPROVE:
        pid = trace.policy_constraints[0].policy_id if trace.policy_constraints else None
        return ErrorAttribution(
            primary_mode=ErrorMode.POLICY_MISALIGNMENT,
            attributed_node=pid,
            explanation="All policies returned PASS, allowing approval of a case that resulted in a negative outcome (y=0).",
            waterfall=waterfall,
            evidence_phi=evidence_phi,
        )

    # (d) Reasoning hop fallacy
    top_hop = waterfall[0].node_id if waterfall else None
    return ErrorAttribution(
        primary_mode=ErrorMode.REASONING_HOP_FALLACY,
        attributed_node=top_hop,
        explanation=f"Feature attribution points to reasoning step {top_hop} as primary error contributor.",
        waterfall=waterfall,
        evidence_phi=evidence_phi,
    )
