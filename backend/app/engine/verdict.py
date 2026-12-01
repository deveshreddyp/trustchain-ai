from __future__ import annotations

from app.engine.domain_pack import DomainPack
from app.schemas import DecisionBlock, MissingField, PolicyResult, PolicyStatus, Verdict


def decide_verdict(
    pack: DomainPack,
    policies: list[PolicyResult],
    missing_fields: list[MissingField],
    conformal_prediction_set: list[str],
    calibrated_conf: float,
    e_m: float,
    escalate_conflicts: int = 0,
) -> DecisionBlock:
    """
    Implement VERDICT LOGIC strict precedence (TRD §4.1):
    1. Any HARD_VETO -> policy.on_veto, autonomous_approval_blocked = True
    2. Any missing mandatory slot -> ABSTAIN_MISSING_DATA with remediation text
    3. Conformal set ambiguous (len == 2) -> MANUAL_REVIEW
       Empty conformal set -> ABSTAIN_MISSING_DATA if E_m > 0 else MANUAL_REVIEW
    4. Set == {APPROVE} and C >= theta_approve + 0.05 * (#SOFT_WARN + escalate_conflicts) -> APPROVE
    5. Set == {REJECT} -> REJECT
    6. Otherwise -> MANUAL_REVIEW
    """
    reasons: list[str] = []
    hard_vetoes = [p for p in policies if p.status == PolicyStatus.HARD_VETO]
    soft_warns = [p for p in policies if p.status == PolicyStatus.SOFT_WARN]
    mandatory_missing = [m for m in missing_fields if m.mandatory]

    verdict: Verdict
    blocked = False

    if hard_vetoes:
        first = hard_vetoes[0]
        verdict = first.on_veto or Verdict.REJECT
        blocked = True
        for p in hard_vetoes:
            reasons.append(f"HARD_VETO:{p.policy_id}")
    elif mandatory_missing:
        verdict = Verdict.ABSTAIN_MISSING_DATA
        blocked = True
        for m in mandatory_missing:
            reasons.append(f"MANDATORY_MISSING:{m.field_id} ({m.remediation_text})")
    elif len(conformal_prediction_set) == 0:
        verdict = Verdict.ABSTAIN_MISSING_DATA if e_m > 0 else Verdict.MANUAL_REVIEW
        blocked = True
        reasons.append("CONFORMAL_EMPTY_SET")
    elif len(conformal_prediction_set) == 2:
        verdict = Verdict.MANUAL_REVIEW
        blocked = True
        reasons.append("CONFORMAL_AMBIGUOUS_SET")
    elif conformal_prediction_set == ["APPROVE"]:
        threshold = pack.theta_approve + 0.05 * (len(soft_warns) + escalate_conflicts)
        if calibrated_conf >= threshold:
            verdict = Verdict.APPROVE
            blocked = False
            reasons.append(f"CONFORMAL_APPROVE:C={calibrated_conf:.4f}>={threshold:.2f}")
        else:
            verdict = Verdict.MANUAL_REVIEW
            blocked = True
            reasons.append(f"CONFIDENCE_BELOW_THRESHOLD:C={calibrated_conf:.4f}<{threshold:.2f}")
    elif conformal_prediction_set == ["REJECT"]:
        verdict = Verdict.REJECT
        blocked = True
        reasons.append("CONFORMAL_REJECT")
    else:
        verdict = Verdict.MANUAL_REVIEW
        blocked = True
        reasons.append("FALLBACK_MANUAL_REVIEW")

    # Runtime safety invariant: HARD_VETO and APPROVE can NEVER co-exist
    if hard_vetoes and verdict == Verdict.APPROVE:
        raise AssertionError("Safety invariant violated: HARD_VETO co-existed with APPROVE")

    return DecisionBlock(
        verdict=verdict,
        autonomous_approval_blocked=blocked,
        reasons=reasons,
    )
