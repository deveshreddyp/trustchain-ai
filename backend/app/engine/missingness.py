from __future__ import annotations

import copy
import numpy as np

from app.config import settings
from app.engine.calibration import calibrated_confidence, conformal_set, temperature_scaled_prob
from app.engine.conflict_nli import detect_conflicts
from app.engine.domain_pack import DomainPack, RequiredSlotSpec
from app.engine.policy_gate import evaluate_policies
from app.engine.reasoning import build_reasoning_path
from app.engine.scoring import ScoringModel
from app.engine.verdict import decide_verdict
from app.schemas import EvidenceClaim, MissingField, SourceProvenance, SourceType, Verdict


def compute_epistemic_uncertainty(
    pack: DomainPack, missing_slot_ids: list[str]
) -> tuple[float, dict[str, float]]:
    """M5: normalized criticality weights omega_k and E_m = min(1, sum omega_k * m_k)."""
    if not pack.required_slots:
        return 0.0, {}
    total_crit = sum(s.criticality for s in pack.required_slots)
    if total_crit <= 0:
        return 0.0, {s.field_id: 0.0 for s in pack.required_slots}
    omegas = {s.field_id: s.criticality / total_crit for s in pack.required_slots}
    missing_set = set(missing_slot_ids)
    e_m = min(1.0, sum(omegas[s.field_id] for s in pack.required_slots if s.field_id in missing_set))
    return round(float(e_m), 6), omegas


def _draw_imputation_samples(
    slot: RequiredSlotSpec, n_draws: int, rng: np.random.Generator
) -> list[float | str]:
    imp = slot.imputation
    if imp.dist == "uniform":
        lo = float(imp.low if imp.low is not None else 0.0)
        hi = float(imp.high if imp.high is not None else 1.0)
        return [float(x) for x in rng.uniform(lo, hi, size=n_draws)]
    if imp.dist == "normal":
        mu = float(imp.mean if imp.mean is not None else 0.0)
        sd = float(imp.std if imp.std is not None else 1.0)
        return [float(x) for x in rng.normal(mu, sd, size=n_draws)]
    if imp.dist == "categorical":
        vals = imp.values or ["MATCH", "MISMATCH"]
        probs = imp.probs
        idx = rng.choice(len(vals), size=n_draws, p=probs)
        return [vals[int(i)] for i in idx]
    return [0.0] * n_draws


def analyze_missing_fields(
    pack: DomainPack,
    claims: list[EvidenceClaim],
    missing_slot_ids: list[str],
    scoring_model: ScoringModel,
    temperature_T: float,
    q_hat: float,
    current_verdict: Verdict,
    n_draws: int = 500,
    seed: int = settings.SEED,
) -> tuple[float, list[MissingField]]:
    """
    Compute E_m (M5) and N=500 Monte Carlo counterfactual flip probability (M15) for each missing slot.
    Reuses cached/skipped NLI (numeric/categorical recomputation only) to stay < 300 ms.
    """
    e_m, omegas = compute_epistemic_uncertainty(pack, missing_slot_ids)
    if not missing_slot_ids:
        return 0.0, []

    mean_rel = (
        sum(c.source_provenance.reliability_weight for c in claims) / len(claims)
        if claims
        else 0.5
    )

    missing_out: list[MissingField] = []
    for slot_idx, slot in enumerate(pack.required_slots):
        if slot.field_id not in missing_slot_ids:
            continue

        rng = np.random.default_rng(seed + slot_idx * 1009)
        samples = _draw_imputation_samples(slot, n_draws, rng)
        remaining_missing = [m for m in missing_slot_ids if m != slot.field_id]
        e_m_after, _ = compute_epistemic_uncertainty(pack, remaining_missing)
        mandatory_after = sum(
            1 for s in pack.required_slots if s.field_id in remaining_missing and s.mandatory
        )

        flips = 0
        confs: list[float] = []
        verdicts_seen: list[Verdict] = []
        best_c = -1.0
        worst_c = 2.0
        optimistic_v = current_verdict
        pessimistic_v = current_verdict

        target_attr = slot.imputation.adds_to_attribute

        for sample_val in samples:
            sim_claims = [c.model_copy(deep=True) for c in claims]
            if target_attr:
                existing = [c for c in sim_claims if c.attribute_key == target_attr]
                if existing and isinstance(existing[0].extracted_value, (int, float)) and isinstance(sample_val, (int, float)):
                    existing[0].extracted_value = float(existing[0].extracted_value) + float(sample_val)
                else:
                    sim_claims.append(
                        EvidenceClaim(
                            evidence_id=f"ev_sim_{slot_idx}",
                            claim=f"Simulated resolution for {slot.field_id}",
                            attribute_key=target_attr,
                            scope=sim_claims[0].scope if sim_claims else {},
                            extracted_value=sample_val,
                            unit=None,
                            source_provenance=SourceProvenance(
                                source_id=f"sim_{slot.field_id}",
                                source_type=SourceType.AUDITED_REPORT,
                                document_sha256="0" * 64,
                                locator="sim#0",
                                alpha=20.0,
                                beta=3.0,
                                reliability_weight=20.0 / 23.0,
                            ),
                            extraction_backend="fixture",
                        )
                    )

            # Re-run conflicts (skip NLI for speed) -> reasoning -> scoring -> confidence -> conformal -> policy -> verdict
            sim_conflicts, sim_pc, sim_resolved = detect_conflicts(sim_claims, pack, skip_nli=True)
            _, sim_feats = build_reasoning_path(
                sim_claims, sim_conflicts, sim_resolved, remaining_missing, pack, graph=None
            )
            z, _, _ = scoring_model.logit(sim_feats)
            p = temperature_scaled_prob(z, temperature_T)
            c = calibrated_confidence(p, mean_rel, sim_pc, e_m_after)
            cset = conformal_set(c, q_hat)
            sim_pols = evaluate_policies(pack, sim_feats, sim_conflicts, mandatory_after, c)
            esc_cnt = sum(1 for cf in sim_conflicts if cf.resolution_strategy.value == "ESCALATE")
            # Build lightweight dummy missing list for remaining mandatory check
            rem_missing_objs = [
                MissingField(
                    field_id=s.field_id,
                    criticality_weight=omegas.get(s.field_id, 0.0),
                    mandatory=s.mandatory,
                    counterfactual_flip_probability=0.0,
                    optimistic_verdict=current_verdict,
                    pessimistic_verdict=current_verdict,
                    remediation_text=s.remediation_text,
                )
                for s in pack.required_slots
                if s.field_id in remaining_missing
            ]
            dec = decide_verdict(pack, sim_pols, rem_missing_objs, cset, c, e_m_after, esc_cnt)
            v = dec.verdict
            verdicts_seen.append(v)
            confs.append(c)
            if v != current_verdict:
                flips += 1
            if c > best_c or (v == Verdict.APPROVE and optimistic_v != Verdict.APPROVE):
                best_c = c
                optimistic_v = v
            if c < worst_c:
                worst_c = c
                pessimistic_v = v

        flip_prob = round(flips / max(n_draws, 1), 4)
        missing_out.append(
            MissingField(
                field_id=slot.field_id,
                description=slot.description,
                criticality_weight=round(omegas.get(slot.field_id, 0.0), 4),
                mandatory=slot.mandatory,
                counterfactual_flip_probability=flip_prob,
                optimistic_verdict=optimistic_v,
                pessimistic_verdict=pessimistic_v,
                expected_confidence_if_resolved=round(float(np.mean(confs)), 4) if confs else 0.5,
                remediation_text=slot.remediation_text,
            )
        )

    # Rank by flip_probability desc, ties by criticality_weight desc
    missing_out.sort(key=lambda m: (-m.counterfactual_flip_probability, -m.criticality_weight))
    return e_m, missing_out
