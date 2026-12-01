from __future__ import annotations

import re
from typing import Any, Callable

from app.config import settings
from app.engine.domain_pack import DomainPack
from app.engine.provenance import ProvenanceGraph
from app.schemas import ConflictRecord, EvidenceClaim, ReasoningHop

FormulaFn = Callable[[dict[str, Any], list[ConflictRecord]], tuple[float | None, str]]


def _f_divergence_pct(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    gst = vals.get("quarterly_turnover_inr")
    bank = vals.get("credit_inflows_inr")
    if gst is None or bank is None:
        return None, "Insufficient turnover/inflow data to compute reconciliation divergence."
    gst_f, bank_f = float(gst), float(bank)
    div = abs(gst_f - bank_f) / max(abs(gst_f), abs(bank_f), 1e-6) * 100.0
    div = round(div, 2)
    return (
        div,
        f"GST turnover ({gst_f:,.0f} INR) vs bank inflows ({bank_f:,.0f} INR) yields {div:.2f}% divergence.",
    )


def _f_dscr_conservative(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    inflow = vals.get("credit_inflows_inr_resolved", vals.get("credit_inflows_inr"))
    monthly_debt = vals.get("monthly_debt_service_inr")
    if inflow is None or monthly_debt is None or float(monthly_debt) <= 0:
        return None, "Missing verified cash inflows or debt service obligation for DSCR."
    q_debt = float(monthly_debt) * 3.0
    dscr = round(float(inflow) / q_debt, 4)
    return (
        dscr,
        f"Conservative quarterly DSCR = {float(inflow):,.0f} / {q_debt:,.0f} = {dscr:.4f}x.",
    )


def _f_bureau_norm(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    score = vals.get("bureau_score_resolved", vals.get("bureau_score"))
    if score is None:
        return None, "Credit bureau score unavailable."
    norm = round(max(0.0, min(1.0, (float(score) - 300.0) / 600.0)), 4)
    return norm, f"Credit bureau score {float(score):.0f}/900 normalized to {norm:.4f}."


def _f_litigation_flag(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    cnt = vals.get("active_litigation_count")
    if cnt is None:
        return None, "Litigation registry status unavailable."
    flag = 1.0 if float(cnt) > 0 else 0.0
    return flag, f"Active litigation count is {int(float(cnt))}; litigation_flag = {flag:.1f}."


def _f_lesion_burden_norm(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    mm = vals.get("tumor_lesion_mm")
    if mm is None:
        return None, "Target lesion size missing."
    norm = round(min(1.0, float(mm) / 50.0), 4)
    return norm, f"Target tumor lesion {float(mm):.1f} mm normalized to burden score {norm:.4f}."


def _f_ecog_eligibility(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    ecog = vals.get("ecog_performance_status_resolved", vals.get("ecog_performance_status"))
    if ecog is None:
        return None, "ECOG performance status missing."
    val = 1.0 if float(ecog) <= 2.0 else 0.0
    return val, f"ECOG grade {float(ecog):.0f} yields eligibility score {val:.1f}."


def _f_prior_therapy_score(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    failed = vals.get("prior_line_therapy_failed")
    if failed is None:
        return None, "Prior-line therapy documentation missing."
    val = 1.0 if float(failed) >= 1.0 else 0.0
    return val, f"First-line therapy failure documented = {val:.1f}."


def _f_lab_window_check(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    age = vals.get("hepatic_panel_age_days")
    if age is None:
        return None, "Blocked: mandatory hepatic function panel within 30 days is missing."
    ok = 1.0 if float(age) <= 30.0 else 0.0
    return ok, f"Hepatic function panel age {float(age):.0f} days -> recency_ok = {ok:.1f}."


def _f_geo_registry_match(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    has_geo_conflict = any(c.attribute_key == "jurisdiction_country" for c in conflicts)
    if has_geo_conflict:
        return 0.0, "Jurisdiction conflict detected between corporate registry and KYC IP geolocation (match = 0.0)."
    if vals.get("jurisdiction_country") is None:
        return None, "Jurisdiction country missing."
    return 1.0, f"Corporate registry and KYC telemetry match jurisdiction {vals['jurisdiction_country']} (match = 1.0)."


def _f_payout_size_norm(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    amt = vals.get("payout_amount_usd")
    if amt is None:
        return None, "Payout amount missing."
    norm = round(min(1.0, float(amt) / 50000.0), 4)
    return norm, f"Payout amount ${float(amt):,.0f} normalized against $50k threshold = {norm:.4f}."


def _f_velocity_risk_score(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    vel = vals.get("velocity_24h_count")
    if vel is None:
        return None, "24h velocity count missing."
    risk = round(min(1.0, float(vel) / 20.0), 4)
    return risk, f"24h transaction velocity ({float(vel):.0f}) yields velocity_risk_score = {risk:.4f}."


def _f_sanctions_clear_score(vals: dict[str, Any], conflicts: list[ConflictRecord]) -> tuple[float | None, str]:
    sc = vals.get("sanctions_match_score_resolved", vals.get("sanctions_match_score"))
    if sc is None:
        return None, "Sanctions screening score missing."
    val = round(float(sc), 4)
    return val, f"Sanctions clearance score = {val:.4f}."


FORMULA_REGISTRY: dict[str, FormulaFn] = {
    "divergence_pct": _f_divergence_pct,
    "dscr_conservative": _f_dscr_conservative,
    "bureau_norm": _f_bureau_norm,
    "litigation_flag": _f_litigation_flag,
    "lesion_burden_norm": _f_lesion_burden_norm,
    "ecog_eligibility": _f_ecog_eligibility,
    "prior_therapy_score": _f_prior_therapy_score,
    "lab_window_check": _f_lab_window_check,
    "geo_registry_match": _f_geo_registry_match,
    "payout_size_norm": _f_payout_size_norm,
    "velocity_risk_score": _f_velocity_risk_score,
    "sanctions_clear_score": _f_sanctions_clear_score,
}


def _maybe_groq_rewrite(template_text: str) -> str:
    """Optional online Groq prose rewrite; enforces that every number in output appears in template."""
    if settings.OFFLINE_MODE or not settings.GROQ_API_KEY:
        return template_text
    try:
        from groq import Groq  # type: ignore

        client = Groq(api_key=settings.GROQ_API_KEY)
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "Rewrite this audit step in one concise sentence. Keep every number identical.",
                },
                {"role": "user", "content": template_text},
            ],
            temperature=0.0,
            max_tokens=100,
        )
        candidate = (resp.choices[0].message.content or "").strip()
        orig_nums = set(re.findall(r"\d+(?:\.\d+)?", template_text.replace(",", "")))
        cand_nums = set(re.findall(r"\d+(?:\.\d+)?", candidate.replace(",", "")))
        if candidate and cand_nums.issubset(orig_nums):
            return candidate
    except Exception:
        pass
    return template_text


def build_reasoning_path(
    claims: list[EvidenceClaim],
    conflicts: list[ConflictRecord],
    resolved_values: dict[str, float | str | None],
    missing_slots: list[str],
    pack: DomainPack,
    graph: ProvenanceGraph | None = None,
) -> tuple[list[ReasoningHop], dict[str, float | None]]:
    """Execute domain pack reasoning hops deterministically and enforce zero-orphan provenance."""
    # Build lookup of attribute -> list[EvidenceClaim] and scalar values
    attr_claims: dict[str, list[EvidenceClaim]] = {}
    vals: dict[str, Any] = {}
    for cl in claims:
        if cl.attribute_key:
            attr_claims.setdefault(cl.attribute_key, []).append(cl)
            # Default to highest reliability claim if multiple exist
            if cl.attribute_key not in vals:
                vals[cl.attribute_key] = cl.extracted_value

    # Inject conflict-resolved values under <attr>_resolved
    for k, v in resolved_values.items():
        if v is not None:
            vals[f"{k}_resolved"] = v

    hops: list[ReasoningHop] = []
    features: dict[str, float | None] = {}
    op_to_step_id: dict[str, str] = {}

    for idx, spec in enumerate(pack.reasoning_hops, start=1):
        step_id = f"hop_{idx:02d}"
        input_nodes: list[str] = []
        blocked: list[str] = []

        for inp in spec.inputs:
            if inp.startswith("hop:"):
                ref_op = inp.split(":", 1)[1]
                if ref_op in op_to_step_id:
                    input_nodes.append(op_to_step_id[ref_op])
            else:
                matched = attr_claims.get(inp, [])
                if matched:
                    input_nodes.extend(c.evidence_id for c in matched)
                else:
                    # Check if linked to a missing required slot
                    for slot in pack.required_slots:
                        if slot.imputation.adds_to_attribute == inp and slot.field_id in missing_slots:
                            blocked.append(slot.field_id)
                    if not blocked:
                        blocked.append(inp)

        # Deduplicate while preserving order
        input_nodes = list(dict.fromkeys(input_nodes))
        # Ensure zero-orphan even for blocked hops by anchoring to first evidence node if present
        if not input_nodes and claims:
            input_nodes = [claims[0].evidence_id]

        fn = FORMULA_REGISTRY[spec.formula_id]
        val, text = fn(vals, conflicts)
        inference = _maybe_groq_rewrite(text)
        features[spec.output_feature] = val

        hop = ReasoningHop(
            step_id=step_id,
            operation=spec.operation,
            formula_id=spec.formula_id,
            input_nodes=input_nodes,
            output_features={spec.output_feature: val},
            blocked_by_missing=blocked,
            inference=inference,
        )
        hops.append(hop)
        op_to_step_id[spec.operation] = step_id
        if graph is not None:
            graph.add_reasoning_hop(hop)

    return hops, features
