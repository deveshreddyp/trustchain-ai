from __future__ import annotations

import copy
import math
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
import numpy as np

from app.engine.calibration import (
    aci_update,
    calibrated_confidence,
    compute_q_hat,
    conformal_set,
    refit_temperature,
)
from app.engine.canonical import canonical_bytes
from app.engine.conflict_nli import detect_conflicts
from app.engine.domain_pack import list_domain_packs, load_domain_pack
from app.engine.extraction import extract_evidence, sha256_file
from app.engine.policy_gate import PolicyParseError, evaluate_policies, parse_and_validate_rule
from app.engine.provenance import OrphanReasoningError, ProvenanceGraph
from app.engine.sealing import seal_trace, verify_trace
from app.engine.verdict import decide_verdict
from app.orchestrator import TrustChainOrchestrator
from app.schemas import (
    DecisionTrace,
    PolicyStatus,
    ReasoningHop,
    SourceType,
    Verdict,
)
from app.sim.outcome_simulator import run_replay
from app.storage.audit_ledger import AuditLedger, DuplicateOutcomeError
from app.storage.state_store import StateStore


class TestTrustChainCore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.store = StateStore(self.db_path)
        self.ledger = AuditLedger(self.db_path)
        self.orch = TrustChainOrchestrator(store=self.store, ledger=self.ledger)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_01_canonical_bytes_stability(self) -> None:
        a = {"b": 0.1 + 0.2, "a": 1, "nested": {"y": 2.0000001, "x": 3}}
        b = {"a": 1, "nested": {"x": 3, "y": 2.0000002}, "b": 0.3}
        self.assertEqual(canonical_bytes(a), canonical_bytes(b))

    def test_02_domain_packs_and_hero_arithmetic(self) -> None:
        packs = list_domain_packs()
        self.assertEqual(len(packs), 3)
        div = round((18200000.0 - 9450000.0) / 18200000.0 * 100.0, 2)
        self.assertEqual(div, 48.08)

    def test_03_provenance_zero_orphan_and_sha256(self) -> None:
        pack = load_domain_pack("b2b_credit_underwriting")
        claims, _, _ = extract_evidence(pack, self.store)
        # Verify GOVERNMENT_API reliability == 36/38 == 0.947368
        self.assertAlmostEqual(claims[0].source_provenance.reliability_weight, 36.0 / 38.0, places=4)
        # Verify real SHA-256 matches file bytes
        gst_path = Path(__file__).resolve().parents[1] / "fixtures/b2b_credit/gst_gstr3b_q3.json"
        self.assertEqual(claims[0].source_provenance.document_sha256, sha256_file(gst_path))

        g = ProvenanceGraph()
        for cl in claims:
            g.add_evidence(cl)
        # Orphan hop must raise
        orphan = ReasoningHop(
            step_id="hop_bad",
            operation="FAKE",
            formula_id="fake",
            input_nodes=["ev_999"],
            inference="orphan",
        )
        with self.assertRaises(OrphanReasoningError):
            g.add_reasoning_hop(orphan)
        g.assert_valid_dag()

    def test_04_conflict_detection_m2_m3_m4(self) -> None:
        pack = load_domain_pack("b2b_credit_underwriting")
        claims, _, _ = extract_evidence(pack, self.store)
        conflicts, p_c, resolved = detect_conflicts(claims, pack)
        self.assertEqual(len(conflicts), 1)
        cf = conflicts[0]
        self.assertEqual(cf.numeric_divergence_pct, 48.08)
        self.assertEqual(cf.contradiction_score, 1.0)
        self.assertEqual(cf.severity.value, "HIGH")
        self.assertEqual(cf.resolved_value, 9450000.0)
        expected_pc = 1.0 - math.exp(-0.85 * (36.0 / 38.0) * (12.0 / 16.0) * 1.0)
        self.assertAlmostEqual(p_c, expected_pc, places=4)

    def test_05_hero_clinical_aml_end_to_end(self) -> None:
        # Hero B2B Credit -> MANUAL_ESCROW_REVIEW (POL_CREDIT_04 HARD_VETO)
        hero = self.orch.evaluate("b2b_credit_underwriting")
        trace = DecisionTrace.model_validate(hero["trace"])
        self.assertEqual(trace.decision.verdict, Verdict.MANUAL_ESCROW_REVIEW)
        self.assertTrue(trace.decision.autonomous_approval_blocked)
        self.assertEqual(trace.reasoning_path[0].output_features["divergence_pct"], 48.08)
        self.assertAlmostEqual(trace.reasoning_path[1].output_features["dscr_verified"], 9450000.0 / 7200000.0, places=4)

        # What-If verified escrow -> flips toward APPROVE
        cf_res = self.orch.evaluate(
            "b2b_credit_underwriting",
            resolve_fields={"secondary_escrow_bank_statement": "VERIFIED"},
            write_ledger=False,
        )
        self.assertEqual(cf_res["trace"]["4_conflicting_evidence"], [])
        self.assertIn("APPROVE", cf_res["trace"]["3_uncertainty"]["conformal_prediction_set"])
        self.assertEqual(cf_res["trace"]["5_policy_constraints"][0]["status"], "PASS")

        # Clinical Prior Auth -> ABSTAIN_MISSING_DATA
        clin = self.orch.evaluate("clinical_prior_auth")
        self.assertEqual(clin["trace"]["6_decision"]["verdict"], "ABSTAIN_MISSING_DATA")

        # FinTech AML -> MANUAL_ESCROW_REVIEW
        aml = self.orch.evaluate("fintech_aml_payout")
        self.assertEqual(aml["trace"]["6_decision"]["verdict"], "MANUAL_ESCROW_REVIEW")

    def test_06_calibration_shrink_t_refit_and_aci(self) -> None:
        # Shrink toward 0.5 as P_c or E_m increases
        c_clean = calibrated_confidence(0.92, 0.9, 0.0, 0.0)
        c_noisy = calibrated_confidence(0.92, 0.9, 0.5, 0.3)
        self.assertLess(abs(c_noisy - 0.5), abs(c_clean - 0.5))

        # T refit reduces NLL on deliberately over-confident logits
        rng = np.random.default_rng(42)
        z = rng.normal(0, 3.0, size=100)
        p_true = 1.0 / (1.0 + np.exp(-z / 2.0))
        y = (rng.uniform(size=100) < p_true).astype(int)
        T_new = refit_temperature(z.tolist(), y.tolist(), 1.0)
        self.assertGreater(T_new, 1.3)

        # ACI coverage stays within 0.90 +/- 0.05 over 500 simulated steps
        alpha_t = 0.10
        scores = list(rng.uniform(0.0, 1.0, size=50))
        covered = 0
        for t in range(500):
            q_hat = compute_q_hat(scores[-200:], alpha_t)
            c_t = float(rng.uniform(0.05, 0.95))
            y_t = 1 if float(rng.uniform()) < c_t else 0
            cset = conformal_set(c_t, q_hat)
            lbl = "APPROVE" if y_t == 1 else "REJECT"
            err = 0 if lbl in cset else 1
            if err == 0:
                covered += 1
            scores.append((1.0 - c_t) if y_t == 1 else c_t)
            alpha_t = aci_update(alpha_t, err, alpha_target=0.10, gamma=0.005)
        emp_cov = covered / 500.0
        self.assertTrue(0.85 <= emp_cov <= 0.95, f"ACI coverage out of bounds: {emp_cov}")

    def test_07_policy_ast_security_and_1000_fuzz_invariant(self) -> None:
        with self.assertRaises(PolicyParseError):
            parse_and_validate_rule("__import__('os').system('echo hacked')")
        with self.assertRaises(PolicyParseError):
            parse_and_validate_rule("dscr_verified.__class__")

        pack = load_domain_pack("b2b_credit_underwriting")
        rng = np.random.default_rng(42)
        for _ in range(1000):
            feats = {
                "divergence_pct": float(rng.uniform(0, 60)),
                "dscr_verified": float(rng.uniform(0.2, 3.0)),
                "bureau_score_norm": float(rng.uniform(0, 1)),
                "litigation_flag": float(rng.choice([0.0, 1.0])),
            }
            pols = evaluate_policies(pack, feats, [], 0, float(rng.uniform(0, 1)))
            c = float(rng.uniform(0, 1))
            dec = decide_verdict(pack, pols, [], ["APPROVE"], c, 0.0)
            has_veto = any(p.status == PolicyStatus.HARD_VETO for p in pols)
            self.assertFalse(has_veto and dec.verdict == Verdict.APPROVE)

    def test_08_sealing_tamper_100_edits_and_append_only(self) -> None:
        res = self.orch.evaluate("b2b_credit_underwriting")
        tid = res["trace"]["trace_id"]
        rec = self.ledger.get_decision_record(tid)
        assert rec is not None

        # Untouched trace is valid
        v_ok = verify_trace(rec["trace_dict"], rec["manifest"], rec["trace_dict"], rec["prev_sha256"])
        self.assertTrue(v_ok["valid"])

        # Change 1 digit in extracted_value -> pinpoints 1_evidence_used index 0
        tampered = copy.deepcopy(rec["trace_dict"])
        tampered["1_evidence_used"][0]["extracted_value"] = 18200001.0
        v_bad = verify_trace(tampered, rec["manifest"], rec["trace_dict"], rec["prev_sha256"])
        self.assertFalse(v_bad["valid"])
        self.assertEqual(v_bad["tampered"][0]["stage"], "1_evidence_used")
        self.assertEqual(v_bad["tampered"][0]["index"], 0)
        self.assertIn("extracted_value", v_bad["tampered"][0]["field_path"])

        # 100 random single-field tampers -> 100% detected
        rng = np.random.default_rng(42)
        detected = 0
        for i in range(100):
            t_copy = copy.deepcopy(rec["trace_dict"])
            choice = i % 4
            if choice == 0:
                idx = int(rng.integers(0, len(t_copy["1_evidence_used"])))
                t_copy["1_evidence_used"][idx]["claim"] += " "
            elif choice == 1:
                idx = int(rng.integers(0, len(t_copy["2_reasoning_path"])))
                t_copy["2_reasoning_path"][idx]["inference"] += "!"
            elif choice == 2:
                t_copy["3_uncertainty"]["calibrated_confidence"] = round(
                    t_copy["3_uncertainty"]["calibrated_confidence"] + 0.001, 6
                )
            else:
                t_copy["6_decision"]["verdict"] = "APPROVE"
            chk = verify_trace(t_copy, rec["manifest"], rec["trace_dict"], rec["prev_sha256"])
            if not chk["valid"]:
                detected += 1
        self.assertEqual(detected, 100)

        # Append-only SQLite triggers reject UPDATE and DELETE
        conn = sqlite3.connect(str(self.db_path))
        with self.assertRaises(sqlite3.DatabaseError):
            conn.execute("UPDATE ledger SET record_sha256 = 'deadbeef' WHERE seq = 1")
        with self.assertRaises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM ledger WHERE seq = 1")
        conn.close()

        # Adding outcome does NOT break original decision seal; second outcome raises DuplicateOutcomeError
        self.orch.record_outcome(
            tid,
            ground_truth_label=0,
            actual_outcome="Fraud confirmed",
            verified_sources={"gst_portal_api": True, "applicant_bank_pdf": False},
        )
        exported = self.ledger.export_trace(tid)
        assert exported is not None
        self.assertEqual(exported["7_post_decision_outcome"]["status"], "RECORDED")
        v_after = verify_trace(exported, rec["manifest"], rec["trace_dict"], rec["prev_sha256"])
        self.assertTrue(v_after["valid"])
        self.assertTrue(self.ledger.verify_chain()["valid"])

        with self.assertRaises(DuplicateOutcomeError):
            self.orch.record_outcome(tid, ground_truth_label=0, actual_outcome="Duplicate")

    def test_09_replay_50_outcomes_ece_and_source_decay(self) -> None:
        rep = run_replay(self.store, domain="b2b_credit_underwriting", n=50, seed=42)
        self.assertEqual(rep["n_steps"], 50)
        # Unreliable source reliability should drop below initial 0.75
        self.assertLess(rep["unreliable_source_reliability_after"], 0.75)


if __name__ == "__main__":
    unittest.main(verbosity=2)
