from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.orchestrator import TrustChainOrchestrator
from app.storage.audit_ledger import AuditLedger
from app.storage.state_store import StateStore


def run_latency_benchmark(n_runs: int = 100) -> dict[str, float]:
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "bench.db"
        store = StateStore(db)
        ledger = AuditLedger(db)
        orch = TrustChainOrchestrator(store=store, ledger=ledger)

        # Load hero claims and pad with 10 extra non-conflicting evidence nodes -> 15 total
        manifest_path = Path(__file__).resolve().parents[1] / "fixtures/b2b_credit/case_manifest.json"
        base_claims = json.loads(manifest_path.read_text(encoding="utf-8"))["claims"]
        padded = list(base_claims)
        for k in range(10):
            padded.append(
                {
                    "claim": f"Auxiliary audited schedule item #{k+1} confirms operational compliance.",
                    "attribute_key": f"aux_schedule_{k+1}",
                    "scope": {"period": "2026-Q3", "entity": "Apex Precision Components"},
                    "extracted_value": float(100 + k),
                    "unit": "index",
                    "source_id": "icici_escrow_audit",
                    "source_type": "AUDITED_REPORT",
                    "locator": f"aux_schedule.json#$.item_{k+1}",
                }
            )
        assert len(padded) == 15

        latencies = []
        backend = "heuristic"
        for i in range(n_runs):
            t0 = time.perf_counter()
            res = orch.evaluate(
                domain_pack_id="b2b_credit_underwriting",
                documents=padded,
                write_ledger=False,
            )
            latencies.append((time.perf_counter() - t0) * 1000.0)
            backend = res["trace"]["nli_backend"]

        p50 = float(np.percentile(latencies, 50))
        p95 = float(np.percentile(latencies, 95))
        mean_ms = float(np.mean(latencies))
        print(f"Latency ({n_runs} runs, 15 evidence nodes, backend={backend}):")
        print(f"  Mean={mean_ms:.2f} ms | P50={p50:.2f} ms | P95={p95:.2f} ms")
        return {"backend": backend, "mean_ms": round(mean_ms, 2), "p50_ms": round(p50, 2), "p95_ms": round(p95, 2)}


if __name__ == "__main__":
    run_latency_benchmark(100)
