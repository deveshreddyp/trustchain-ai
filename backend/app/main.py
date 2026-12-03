from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.engine.calibration import compute_ece
from app.engine.conflict_nli import get_nli_scorer
from app.engine.domain_pack import list_domain_packs
from app.engine.sealing import verify_trace
from app.orchestrator import TrustChainOrchestrator
from app.schemas import (
    CounterfactualRequest,
    EvaluateRequest,
    OutcomeRequest,
    ReplayRequest,
    VerifyRequest,
)
from app.sim.outcome_simulator import run_replay
from app.sim.reset_demo import reset_demo
from app.storage.audit_ledger import AuditLedger, DuplicateOutcomeError
from app.storage.state_store import StateStore

_main_loop: asyncio.AbstractEventLoop | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _main_loop
    _main_loop = asyncio.get_running_loop()
    yield
    _main_loop = None


app = FastAPI(
    title="TrustChain AI — Self-Auditing Epistemic Decision Engine",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = StateStore(settings.DB_PATH)
ledger = AuditLedger(settings.DB_PATH)
orchestrator = TrustChainOrchestrator(store=store, ledger=ledger)

# Active WebSocket connections keyed by case_id (plus "global" broadcast channel)
_ws_clients: dict[str, list[WebSocket]] = {}
_graph_cache: dict[str, dict[str, Any]] = {}


async def _broadcast_ws(channel: str, event: dict[str, Any]) -> None:
    channels = [channel] if channel == "global" else [channel, "global"]
    for ch in channels:
        dead: list[WebSocket] = []
        for ws in list(_ws_clients.get(ch, [])):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            if ch in _ws_clients and ws in _ws_clients[ch]:
                _ws_clients[ch].remove(ws)


def _sync_emit(channel: str, event: dict[str, Any]) -> None:
    if _main_loop is not None and _main_loop.is_running():
        try:
            running = asyncio.get_running_loop()
            if running is _main_loop:
                running.create_task(_broadcast_ws(channel, event))
                return
        except RuntimeError:
            pass
        asyncio.run_coroutine_threadsafe(_broadcast_ws(channel, event), _main_loop)
        return
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_broadcast_ws(channel, event))
    except RuntimeError:
        pass


def _reconstruct_documents(trace_dict: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Reconstruct structured documents from a stored trace's 1_evidence_used claims."""
    evidence = trace_dict.get("1_evidence_used") or []
    if not evidence:
        return None
    docs: list[dict[str, Any]] = []
    for ev in evidence:
        prov = ev.get("source_provenance") or {}
        if "claim" not in ev or "source_id" not in prov:
            continue
        docs.append(
            {
                "claim": ev["claim"],
                "attribute_key": ev.get("attribute_key"),
                "scope": ev.get("scope", {}),
                "extracted_value": ev.get("extracted_value"),
                "unit": ev.get("unit"),
                "source_id": prov["source_id"],
                "source_type": prov.get("source_type", "SELF_DECLARED"),
                "locator": prov.get("locator", "inline#0"),
            }
        )
    return docs or None


@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    scorer = get_nli_scorer()
    return {
        "status": "ok",
        "offline_mode": settings.OFFLINE_MODE,
        "nli_backend": scorer.backend,
        "domain_packs": [p.id for p in list_domain_packs(settings.DOMAIN_PACKS_DIR)],
    }


@app.post("/api/v1/decisions/evaluate")
def evaluate_decision(req: EvaluateRequest) -> dict[str, Any]:
    channel = req.case_id or req.domain_pack
    try:
        res = orchestrator.evaluate(
            domain_pack_id=req.domain_pack,
            documents=req.documents,
            inject_conflict=req.inject_conflict,
            write_ledger=True,
            emit_event=lambda ev: _sync_emit(channel, ev),
        )
        trace_id = res["trace"]["trace_id"]
        _graph_cache[trace_id] = res["graph"]
        return res
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"error": {"code": "PACK_NOT_FOUND", "message": str(exc)}})
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"error": {"code": "EVALUATE_ERROR", "message": str(exc)}})


@app.get("/api/v1/decisions/{trace_id}")
def get_decision(trace_id: str) -> dict[str, Any]:
    trace = ledger.export_trace(trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "Trace not found"}})
    return trace


@app.get("/api/v1/decisions/{trace_id}/graph")
def get_decision_graph(trace_id: str) -> dict[str, Any]:
    if trace_id in _graph_cache:
        return _graph_cache[trace_id]
    trace = ledger.export_trace(trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "Trace not found"}})
    # Rebuild lightweight graph from stored claims if not cached
    docs = _reconstruct_documents(trace)
    res = orchestrator.evaluate(domain_pack_id=trace["domain_pack"], documents=docs, write_ledger=False)
    return res["graph"]


@app.post("/api/v1/decisions/{trace_id}/counterfactual")
def run_counterfactual(trace_id: str, req: CounterfactualRequest) -> dict[str, Any]:
    rec = ledger.get_decision_record(trace_id)
    if rec is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "Trace not found"}})
    trace_dict = rec["trace_dict"]
    domain = trace_dict["domain_pack"]
    docs = _reconstruct_documents(trace_dict)
    sim = orchestrator.evaluate(
        domain_pack_id=domain,
        documents=docs,
        inject_conflict=req.include_injection,
        resolve_fields=req.resolve_fields,
        exclude_evidence=req.exclude_evidence,
        write_ledger=False,  # Counterfactuals are NEVER written to the ledger
    )
    return {
        "simulated": True,
        "uncertainty": sim["trace"]["3_uncertainty"],
        "conflicts": sim["trace"]["4_conflicting_evidence"],
        "policies": sim["trace"]["5_policy_constraints"],
        "verdict": sim["trace"]["6_decision"]["verdict"],
        "autonomous_approval_blocked": sim["trace"]["6_decision"]["autonomous_approval_blocked"],
        "reasons": sim["trace"]["6_decision"]["reasons"],
        "graph": sim["graph"],
    }


@app.post("/api/v1/decisions/{trace_id}/outcome")
def post_outcome(trace_id: str, req: OutcomeRequest) -> dict[str, Any]:
    try:
        res = orchestrator.record_outcome(
            trace_id=trace_id,
            ground_truth_label=req.ground_truth_label,
            actual_outcome=req.actual_outcome,
            verified_sources=req.verified_sources,
            verified_values=req.verified_values,
        )
        _sync_emit("global", {"type": "OUTCOME", "stage": 7, "payload": res, "t_ms": 0.0})
        return res
    except KeyError as exc:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": str(exc)}})
    except DuplicateOutcomeError as exc:
        raise HTTPException(status_code=409, detail={"error": {"code": "DUPLICATE_OUTCOME", "message": str(exc)}})


@app.post("/api/v1/decisions/{trace_id}/verify")
def post_verify(trace_id: str, req: VerifyRequest) -> dict[str, Any]:
    rec = ledger.get_decision_record(trace_id)
    if rec is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "Trace not found"}})
    return verify_trace(
        trace_json=req.trace_json,
        stored_manifest=rec["manifest"],
        stored_canonical_trace=rec["trace_dict"],
        prev_trace_sha256=rec["prev_sha256"],
    )


@app.get("/api/v1/ledger/verify-chain")
def get_verify_chain() -> dict[str, Any]:
    return ledger.verify_chain()


@app.get("/api/v1/calibration/metrics")
def get_calibration_metrics(domain: str = "b2b_credit_underwriting") -> dict[str, Any]:
    window = store.get_calibration_window(limit=settings.CONFORMAL_WINDOW, domain=domain)
    ece, bins = compute_ece([w["c"] for w in window], [w["y"] for w in window], n_bins=10)
    return {
        "domain": domain,
        "calibration_state": store.get_calibration_state(domain=domain),
        "history": store.get_metrics_history(domain=domain),
        "reliability_bins": bins,
        "window_size": len(window),
        "window_ece": ece,
    }


@app.get("/api/v1/sources")
def get_sources() -> dict[str, Any]:
    return {"sources": store.list_sources()}


@app.post("/api/v1/simulator/replay")
def post_replay(req: ReplayRequest) -> dict[str, Any]:
    res = run_replay(
        store=store,
        domain=req.domain,
        n=req.n,
        seed=settings.SEED,
        on_step=lambda payload: _sync_emit("global", {"type": "SIM_STEP", "stage": 7, "payload": payload, "t_ms": 0.0}),
    )
    return res


@app.post("/api/v1/demo/reset")
def post_reset_demo() -> dict[str, Any]:
    global store, ledger, orchestrator
    reset_demo(settings.DB_PATH)
    store = StateStore(settings.DB_PATH)
    ledger = AuditLedger(settings.DB_PATH)
    orchestrator = TrustChainOrchestrator(store=store, ledger=ledger)
    _graph_cache.clear()
    return {"status": "reset", "calibration_state": store.get_calibration_state()}


@app.websocket("/ws/v1/audit-stream/{case_id}")
async def audit_stream(websocket: WebSocket, case_id: str) -> None:
    await websocket.accept()
    _ws_clients.setdefault(case_id, []).append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if case_id in _ws_clients and websocket in _ws_clients[case_id]:
            _ws_clients[case_id].remove(websocket)
