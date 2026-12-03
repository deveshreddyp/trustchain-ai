from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, TypedDict

from app.config import settings
from app.engine.attribution import classify_error, compute_shap_attribution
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
from app.engine.conflict_nli import detect_conflicts, get_nli_scorer
from app.engine.domain_pack import DomainPack, load_domain_pack
from app.engine.extraction import extract_evidence
from app.engine.missingness import analyze_missing_fields, compute_epistemic_uncertainty
from app.engine.policy_gate import evaluate_policies
from app.engine.provenance import ProvenanceGraph
from app.engine.reasoning import build_reasoning_path
from app.engine.scoring import ScoringModel
from app.engine.sealing import seal_trace
from app.engine.verdict import decide_verdict
from app.schemas import (
    CalibrationUpdate,
    DecisionBlock,
    DecisionTrace,
    OutcomeClass,
    OutcomeRecord,
    SourceUpdate,
    UncertaintyBlock,
    Verdict,
)
from app.sim.synthetic_history import bootstrap_domain_models
from app.storage.audit_ledger import AuditLedger
from app.storage.state_store import StateStore

try:
    from langgraph.graph import END, StateGraph  # type: ignore
    _HAS_LANGGRAPH = True
except ImportError:
    _HAS_LANGGRAPH = False


class PipelineState(TypedDict, total=False):
    trace_id: str
    timestamp_utc: str
    domain_pack_id: str
    pack: DomainPack
    documents: list[dict[str, Any]] | None
    inject_conflict: bool
    resolve_fields: dict[str, str] | None
    exclude_evidence: list[str] | None
    write_ledger: bool
    extraction_backend: str
    nli_backend: str
    claims: list[Any]
    missing_slot_ids: list[str]
    graph: ProvenanceGraph
    conflicts: list[Any]
    p_c: float
    resolved_values: dict[str, Any]
    hops: list[Any]
    features: dict[str, float | None]
    imputed_features: dict[str, float]
    scoring_model: ScoringModel
    raw_logit: float
    temperature_T: float
    temp_prob: float
    mean_rel: float
    e_m: float
    calibrated_conf: float
    cset: list[Any]
    alpha_t: float
    q_hat: float
    cold_start: bool
    missing_fields: list[Any]
    policies: list[Any]
    decision: DecisionBlock
    uncertainty: UncertaintyBlock
    trace_dict: dict[str, Any]
    timings_ms: dict[str, float]
    error_node: str | None


class TrustChainOrchestrator:
    """8-node LangGraph StateGraph orchestrating the 7-stage TrustChain audit lifecycle."""

    def __init__(
        self,
        store: StateStore,
        ledger: AuditLedger,
        packs_dir: str | None = None,
        fixtures_dir: str | None = None,
    ) -> None:
        self.store = store
        self.ledger = ledger
        self.packs_dir = packs_dir or settings.DOMAIN_PACKS_DIR
        self.fixtures_dir = fixtures_dir or settings.FIXTURES_DIR
        self._ensure_bootstrapped()

    def _ensure_bootstrapped(self) -> None:
        if self.store.load_scoring_model("b2b_credit_underwriting") is None:
            bootstrap_domain_models(self.store, seed=settings.SEED)

    def _get_scoring_model(self, domain: str) -> ScoringModel:
        m = ScoringModel.load(domain, self.store)
        if m is None:
            models = bootstrap_domain_models(self.store, seed=settings.SEED)
            m = models[domain]
        return m

    def evaluate(
        self,
        domain_pack_id: str = "b2b_credit_underwriting",
        documents: list[dict[str, Any]] | None = None,
        inject_conflict: bool = False,
        resolve_fields: dict[str, str] | None = None,
        exclude_evidence: list[str] | None = None,
        write_ledger: bool = True,
        emit_event: Callable[[dict[str, Any]], None] | None = None,
        trace_id_override: str | None = None,
    ) -> dict[str, Any]:
        t0_all = time.perf_counter()
        pack = load_domain_pack(domain_pack_id, self.packs_dir)
        scorer = get_nli_scorer()

        now_dt = datetime.now(timezone.utc)
        trace_id = trace_id_override or f"tc_{now_dt.strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"
        timestamp_utc = now_dt.isoformat().replace("+00:00", "Z")

        state: PipelineState = {
            "trace_id": trace_id,
            "timestamp_utc": timestamp_utc,
            "domain_pack_id": pack.id,
            "pack": pack,
            "documents": documents,
            "inject_conflict": inject_conflict,
            "resolve_fields": resolve_fields,
            "exclude_evidence": exclude_evidence or [],
            "write_ledger": write_ledger,
            "nli_backend": scorer.backend,
            "timings_ms": {},
            "error_node": None,
        }

        def _emit(ev_type: str, stage: int, payload: Any) -> None:
            if emit_event is not None:
                emit_event(
                    {
                        "type": ev_type,
                        "stage": stage,
                        "payload": payload,
                        "t_ms": round((time.perf_counter() - t0_all) * 1000.0, 2),
                    }
                )

        def node_extract(st: PipelineState) -> PipelineState:
            t0 = time.perf_counter()
            _emit("STAGE_STARTED", 1, {"node": "extract_evidence"})
            claims, missing_slots, backend = extract_evidence(
                st["pack"],
                self.store,
                documents=st.get("documents"),
                inject_conflict=bool(st.get("inject_conflict")),
                resolve_fields=st.get("resolve_fields"),
                fixtures_dir=self.fixtures_dir,
            )
            excl = set(st.get("exclude_evidence") or [])
            if excl:
                claims = [c for c in claims if c.evidence_id not in excl]
            graph = ProvenanceGraph()
            for cl in claims:
                graph.add_evidence(cl)
            st["claims"] = claims
            st["missing_slot_ids"] = missing_slots
            st["extraction_backend"] = backend
            st["graph"] = graph
            st["timings_ms"]["extract_evidence"] = round((time.perf_counter() - t0) * 1000.0, 2)
            _emit("EVIDENCE", 1, [c.model_dump() for c in claims])
            return st

        def node_conflicts(st: PipelineState) -> PipelineState:
            t0 = time.perf_counter()
            _emit("STAGE_STARTED", 4, {"node": "detect_conflicts"})
            conflicts, p_c, resolved = detect_conflicts(st["claims"], st["pack"], scorer=scorer)
            for cf in conflicts:
                st["graph"].add_conflict(cf)
            st["conflicts"] = conflicts
            st["p_c"] = p_c
            st["resolved_values"] = resolved
            st["timings_ms"]["detect_conflicts"] = round((time.perf_counter() - t0) * 1000.0, 2)
            _emit("CONFLICT", 4, {"conflicts": [c.model_dump() for c in conflicts], "aleatoric_conflict": p_c})
            return st

        def node_reasoning(st: PipelineState) -> PipelineState:
            t0 = time.perf_counter()
            _emit("STAGE_STARTED", 2, {"node": "build_reasoning_path"})
            hops, features = build_reasoning_path(
                st["claims"],
                st["conflicts"],
                st["resolved_values"],
                st["missing_slot_ids"],
                st["pack"],
                graph=st["graph"],
            )
            model = self._get_scoring_model(st["pack"].id)
            raw_z, imputed, _ = model.logit(features)
            compute_shap_attribution(model, hops, imputed)
            # Update hop shap_contribution in graph nodes
            for h in hops:
                if st["graph"].g.has_node(h.step_id):
                    st["graph"].g.nodes[h.step_id]["shap_contribution"] = h.shap_contribution
            st["hops"] = hops
            st["features"] = features
            st["imputed_features"] = imputed
            st["scoring_model"] = model
            st["raw_logit"] = raw_z
            st["timings_ms"]["build_reasoning_path"] = round((time.perf_counter() - t0) * 1000.0, 2)
            _emit("REASONING", 2, [h.model_dump() for h in hops])
            return st

        def node_uncertainty(st: PipelineState) -> PipelineState:
            t0 = time.perf_counter()
            _emit("STAGE_STARTED", 3, {"node": "quantify_uncertainty"})
            cal = self.store.get_calibration_state(domain=st["pack"].id)
            T = cal["temperature"]
            alpha_t = cal["alpha_t"]
            q_hat = cal["q_hat"]
            cold_start = cal["cold_start"]

            claims = st["claims"]
            mean_rel = (
                sum(c.source_provenance.reliability_weight for c in claims) / len(claims)
                if claims
                else 0.5
            )
            e_m, _ = compute_epistemic_uncertainty(st["pack"], st["missing_slot_ids"])
            p = temperature_scaled_prob(st["raw_logit"], T)
            c = calibrated_confidence(p, mean_rel, st["p_c"], e_m)
            cset = conformal_set(c, q_hat)

            st["temperature_T"] = T
            st["alpha_t"] = alpha_t
            st["q_hat"] = q_hat
            st["cold_start"] = cold_start
            st["mean_rel"] = round(mean_rel, 6)
            st["e_m"] = e_m
            st["temp_prob"] = round(p, 6)
            st["calibrated_conf"] = round(c, 6)
            st["cset"] = cset
            st["timings_ms"]["quantify_uncertainty"] = round((time.perf_counter() - t0) * 1000.0, 2)
            return st

        def node_policies(st: PipelineState) -> PipelineState:
            t0 = time.perf_counter()
            _emit("STAGE_STARTED", 5, {"node": "evaluate_policies"})
            mandatory_cnt = sum(
                1 for s in st["pack"].required_slots if s.field_id in st["missing_slot_ids"] and s.mandatory
            )
            pols = evaluate_policies(
                st["pack"], st["features"], st["conflicts"], mandatory_cnt, st["calibrated_conf"]
            )
            hop_ids = [h.step_id for h in st["hops"]]
            for pol in pols:
                st["graph"].add_policy(pol, hop_ids)
            st["policies"] = pols
            st["timings_ms"]["evaluate_policies"] = round((time.perf_counter() - t0) * 1000.0, 2)
            _emit("POLICY", 5, [p.model_dump() for p in pols])
            return st

        def node_missingness(st: PipelineState) -> PipelineState:
            t0 = time.perf_counter()
            # Preliminary verdict before flip analysis
            esc_cnt = sum(1 for cf in st["conflicts"] if cf.resolution_strategy.value == "ESCALATE")
            prelim_missing = []
            for s in st["pack"].required_slots:
                if s.field_id in st["missing_slot_ids"]:
                    from app.schemas import MissingField
                    prelim_missing.append(
                        MissingField(
                            field_id=s.field_id,
                            criticality_weight=0.0,
                            mandatory=s.mandatory,
                            counterfactual_flip_probability=0.0,
                            optimistic_verdict=Verdict.MANUAL_REVIEW,
                            pessimistic_verdict=Verdict.MANUAL_REVIEW,
                            remediation_text=s.remediation_text,
                        )
                    )
            prelim_dec = decide_verdict(
                st["pack"], st["policies"], prelim_missing, st["cset"], st["calibrated_conf"], st["e_m"], esc_cnt
            )
            e_m, missing_fields = analyze_missing_fields(
                pack=st["pack"],
                claims=st["claims"],
                missing_slot_ids=st["missing_slot_ids"],
                scoring_model=st["scoring_model"],
                temperature_T=st["temperature_T"],
                q_hat=st["q_hat"],
                current_verdict=prelim_dec.verdict,
                n_draws=500,
                seed=settings.SEED,
            )
            st["e_m"] = e_m
            st["missing_fields"] = missing_fields
            st["uncertainty"] = UncertaintyBlock(
                raw_logit=round(st["raw_logit"], 6),
                temperature_T=st["temperature_T"],
                temperature_scaled_prob=st["temp_prob"],
                mean_source_reliability=st["mean_rel"],
                aleatoric_conflict=st["p_c"],
                epistemic_uncertainty=e_m,
                calibrated_confidence=st["calibrated_conf"],
                conformal_prediction_set=st["cset"],
                alpha_t=round(st["alpha_t"], 6),
                q_hat=round(st["q_hat"], 6),
                cold_start=st["cold_start"],
                missing_information=missing_fields,
            )
            st["timings_ms"]["check_missingness"] = round((time.perf_counter() - t0) * 1000.0, 2)
            _emit("UNCERTAINTY", 3, st["uncertainty"].model_dump())
            return st

        def node_emit_decision(st: PipelineState) -> PipelineState:
            t0 = time.perf_counter()
            _emit("STAGE_STARTED", 6, {"node": "emit_decision"})
            esc_cnt = sum(1 for cf in st["conflicts"] if cf.resolution_strategy.value == "ESCALATE")
            dec = decide_verdict(
                st["pack"],
                st["policies"],
                st["missing_fields"],
                st["cset"],
                st["calibrated_conf"],
                st["e_m"],
                esc_cnt,
            )
            st["decision"] = dec

            trace_obj = DecisionTrace(
                trace_id=st["trace_id"],
                timestamp_utc=st["timestamp_utc"],
                domain_pack=st["pack"].id,
                extraction_backend=st["extraction_backend"],
                nli_backend=st["nli_backend"],
                evidence_used=st["claims"],
                reasoning_path=st["hops"],
                uncertainty=st["uncertainty"],
                conflicting_evidence=st["conflicts"],
                policy_constraints=st["policies"],
                decision=dec,
                post_decision_outcome=OutcomeRecord(status="PENDING"),
            )
            raw_dict = trace_obj.model_dump(by_alias=True)
            prev_hash = self.ledger.get_latest_hash()
            sealed_dict, manifest, trace_sha = seal_trace(raw_dict, prev_hash)
            dec.merkle_root = sealed_dict["6_decision"]["merkle_root"]
            dec.prev_trace_sha256 = prev_hash
            dec.trace_sha256 = trace_sha

            st["graph"].add_decision(
                dec,
                [p.policy_id for p in st["policies"]],
                [h.step_id for h in st["hops"]],
            )
            st["graph"].assert_valid_dag()

            if st.get("write_ledger", True):
                self.ledger.append_decision(sealed_dict, manifest, trace_sha, prev_hash)

            st["trace_dict"] = sealed_dict
            st["timings_ms"]["emit_decision"] = round((time.perf_counter() - t0) * 1000.0, 2)
            _emit("DECISION", 6, sealed_dict["6_decision"])
            _emit("SEALED", 6, {"trace_sha256": trace_sha, "merkle_root": dec.merkle_root})
            return st

        def node_await_outcome(st: PipelineState) -> PipelineState:
            st["timings_ms"]["await_outcome_feedback"] = 0.0
            return st

        nodes_sequence = [
            ("extract_evidence", node_extract),
            ("detect_conflicts", node_conflicts),
            ("build_reasoning_path", node_reasoning),
            ("quantify_uncertainty", node_uncertainty),
            ("evaluate_policies", node_policies),
            ("check_missingness", node_missingness),
            ("emit_decision", node_emit_decision),
            ("await_outcome_feedback", node_await_outcome),
        ]

        try:
            if _HAS_LANGGRAPH:
                sg = StateGraph(PipelineState)
                for name, fn in nodes_sequence:
                    sg.add_node(name, fn)
                sg.set_entry_point(nodes_sequence[0][0])
                for i in range(len(nodes_sequence) - 1):
                    sg.add_edge(nodes_sequence[i][0], nodes_sequence[i + 1][0])
                sg.add_edge(nodes_sequence[-1][0], END)
                app_graph = sg.compile()
                state = app_graph.invoke(state)
            else:
                for name, fn in nodes_sequence:
                    state["error_node"] = name
                    state = fn(state)
                state["error_node"] = None
        except Exception as exc:
            # Fail-closed guarantee: emit MANUAL_REVIEW with PIPELINE_ERROR:<node> and still seal
            err_node = state.get("error_node") or "pipeline"
            fail_dec = DecisionBlock(
                verdict=Verdict.MANUAL_REVIEW,
                autonomous_approval_blocked=True,
                reasons=[f"PIPELINE_ERROR:{err_node}:{exc}"],
            )
            fail_uq = state.get("uncertainty") or UncertaintyBlock(
                raw_logit=0.0,
                temperature_T=1.0,
                temperature_scaled_prob=0.5,
                mean_source_reliability=0.5,
                aleatoric_conflict=0.0,
                epistemic_uncertainty=1.0,
                calibrated_confidence=0.5,
                conformal_prediction_set=["APPROVE", "REJECT"],
                alpha_t=settings.ALPHA_TARGET,
                q_hat=0.5,
                cold_start=True,
                missing_information=[],
            )
            trace_obj = DecisionTrace(
                trace_id=state["trace_id"],
                timestamp_utc=state["timestamp_utc"],
                domain_pack=pack.id,
                extraction_backend=state.get("extraction_backend", "fixture"),
                nli_backend=state.get("nli_backend", "heuristic"),
                evidence_used=state.get("claims", []),
                reasoning_path=state.get("hops", []),
                uncertainty=fail_uq,
                conflicting_evidence=state.get("conflicts", []),
                policy_constraints=state.get("policies", []),
                decision=fail_dec,
                post_decision_outcome=OutcomeRecord(status="PENDING"),
            )
            prev_hash = self.ledger.get_latest_hash()
            sealed_dict, manifest, trace_sha = seal_trace(trace_obj.model_dump(by_alias=True), prev_hash)
            if state.get("write_ledger", True):
                self.ledger.append_decision(sealed_dict, manifest, trace_sha, prev_hash)
            state["trace_dict"] = sealed_dict
            if "graph" not in state:
                state["graph"] = ProvenanceGraph()

        state["timings_ms"]["total_ms"] = round((time.perf_counter() - t0_all) * 1000.0, 2)
        return {
            "trace": state["trace_dict"],
            "graph": state["graph"].to_react_flow(),
            "timings_ms": state["timings_ms"],
        }

    def record_outcome(
        self,
        trace_id: str,
        ground_truth_label: int,
        actual_outcome: str,
        verified_sources: dict[str, bool] | None = None,
        verified_values: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        rec = self.ledger.get_decision_record(trace_id)
        if rec is None:
            raise KeyError(f"Trace not found: {trace_id}")

        trace = DecisionTrace.model_validate(rec["trace_dict"])
        pack = load_domain_pack(trace.domain_pack, self.packs_dir)
        model = self._get_scoring_model(trace.domain_pack)

        c = trace.uncertainty.calibrated_confidence
        z = trace.uncertainty.raw_logit
        y = int(ground_truth_label)
        pred_pos = 1 if c >= 0.5 else 0

        if pred_pos == 1 and y == 1:
            oc = OutcomeClass.TRUE_POSITIVE
        elif pred_pos == 1 and y == 0:
            oc = OutcomeClass.FALSE_POSITIVE
        elif pred_pos == 0 and y == 0:
            oc = OutcomeClass.TRUE_NEGATIVE
        else:
            oc = OutcomeClass.FALSE_NEGATIVE

        brier = round((c - float(y)) ** 2, 6)
        true_lbl = "APPROVE" if y == 1 else "REJECT"
        err_t = 0 if true_lbl in trace.uncertainty.conformal_prediction_set else 1
        nonconf = (1.0 - c) if y == 1 else c

        # Infer verified_sources from verified_values if not explicitly provided (M12)
        inferred_sources: dict[str, bool] = dict(verified_sources or {})
        if not inferred_sources and verified_values:
            for ev in trace.evidence_used:
                if ev.attribute_key and ev.attribute_key in verified_values:
                    v_true = verified_values[ev.attribute_key]
                    attr_spec = pack.get_attribute(ev.attribute_key)
                    tau = attr_spec.tau_attr if attr_spec else 20.0
                    if isinstance(v_true, (int, float)) and isinstance(ev.extracted_value, (int, float)):
                        div = abs(float(ev.extracted_value) - float(v_true)) / max(abs(float(v_true)), 1e-6) * 100.0
                        inferred_sources[ev.source_provenance.source_id] = div <= tau
                    else:
                        inferred_sources[ev.source_provenance.source_id] = str(ev.extracted_value) == str(v_true)

        # Recompute SHAP attribution
        imputed_feats: dict[str, float] = {}
        for h in trace.reasoning_path:
            for fk, fv in h.output_features.items():
                imputed_feats[fk] = float(fv) if fv is not None else model.feature_means.get(fk, 0.0)
        _, hop_phi, ev_phi, waterfall = compute_shap_attribution(model, trace.reasoning_path, imputed_feats)
        attribution = classify_error(
            trace, y, inferred_sources, verified_values, hop_phi, ev_phi, waterfall
        )

        # Calibration & Source Beta updates (M10, M11, M12)
        domain_id = trace.domain_pack
        cal_old = self.store.get_calibration_state(domain=domain_id)
        shrink_scale = (
            trace.uncertainty.mean_source_reliability
            * (1.0 - trace.uncertainty.aleatoric_conflict)
            * (1.0 - trace.uncertainty.epistemic_uncertainty)
        )
        seq = self.store.append_calibration_sample(
            trace_id=trace_id,
            z=z,
            c=c,
            y=y,
            set_issued=list(trace.uncertainty.conformal_prediction_set),
            nonconformity=nonconf,
            scale=shrink_scale,
            domain=domain_id,
        )

        source_updates: list[SourceUpdate] = []
        seen_sources: set[str] = set()
        for ev in trace.evidence_used:
            sid = ev.source_provenance.source_id
            if sid in seen_sources:
                continue
            seen_sources.add(sid)
            if sid in inferred_sources:
                upd = self.store.update_source_beta(sid, accurate=bool(inferred_sources[sid]), at_seq=seq)
                source_updates.append(SourceUpdate(**upd))

        window = self.store.get_calibration_window(limit=settings.CONFORMAL_WINDOW, domain=domain_id)
        T_new = refit_temperature(
            [w["z"] for w in window],
            [w["y"] for w in window],
            cal_old["temperature"],
            scales=[w["scale"] for w in window],
        )
        alpha_new = aci_update(cal_old["alpha_t"], err_t, alpha_target=settings.ALPHA_TARGET)
        if len(window) >= 20:
            q_hat_new = compute_q_hat([w["nonconformity"] for w in window], alpha_new)
            cold_start = False
        else:
            q_hat_new = cal_old["q_hat"]
            cold_start = True
        self.store.set_calibration_state(T_new, alpha_new, q_hat_new, cold_start, domain=domain_id)

        # Rolling metrics snapshot
        win_probs = [w["c"] for w in window]
        win_ys = [w["y"] for w in window]
        ece_roll, _ = compute_ece(win_probs, win_ys, n_bins=10)
        brier_roll = round(compute_brier(win_probs, win_ys), 6)
        cov_roll = round(
            sum(1 for w in window if (("APPROVE" if w["y"] == 1 else "REJECT") in w["set_issued"]))
            / max(len(window), 1),
            4,
        )
        self.store.append_metrics_snapshot(ece_roll, brier_roll, cov_roll, T_new, alpha_new, domain=domain_id)

        cal_update = CalibrationUpdate(
            T_old=cal_old["temperature"],
            T_new=T_new,
            alpha_old=round(cal_old["alpha_t"], 6),
            alpha_new=round(alpha_new, 6),
            q_hat_new=round(q_hat_new, 6),
            source_updates=source_updates,
        )

        outcome_rec = OutcomeRecord(
            status="RECORDED",
            ground_truth_label=y,  # type: ignore[arg-type]
            actual_outcome=actual_outcome,
            outcome_class=oc,
            brier_score=brier,
            error_attribution=attribution,
            calibration_update=cal_update,
            recorded_at_utc=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )
        _, outcome_sha = self.ledger.append_outcome(trace_id, outcome_rec.model_dump())
        outcome_rec.outcome_record_sha256 = outcome_sha

        return {
            "trace_id": trace_id,
            "outcome_class": oc.value,
            "brier": brier,
            "error_attribution": attribution.model_dump(),
            "calibration_update": cal_update.model_dump(),
            "metrics": {"ece": ece_roll, "brier_rolling": brier_roll, "coverage_rolling": cov_roll},
            "outcome_record_sha256": outcome_sha,
        }
