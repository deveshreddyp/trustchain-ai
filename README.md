# TrustChain AI — Self-Auditing Epistemic Decision Engine

Built for **SpectoV National Hackathon 2026 (AI Track — SNH-AI-05)**.

TrustChain AI is a deterministic-core, self-auditing decision engine where every decision carries a tamper-evident, 7-stage W3C PROV-DM JSON-LD audit trace, calibrated conformal uncertainty, AST-safe policy enforcement, and closed-loop post-decision learning.

## Architecture

```mermaid
flowchart LR
  UI[React War Room] -- REST / WS --> API[FastAPI Gateway]
  API --> ORCH[LangGraph 8-Node Orchestrator]
  ORCH --> EXT[Extraction & SHA-256] --> GRAPH[PROV-DM Graph]
  ORCH --> NLI[Conflict Detector M2-M4]
  ORCH --> RSN[Reasoning & Logistic Scoring M6]
  ORCH --> UQ[Calibration, Conformal & MC Flip M5,M7-M15]
  ORCH --> POL[AST-Safe Policy Gate] --> VER[Verdict Engine]
  VER --> SEAL[RFC 8785 Merkle Seal] --> LEDGER[(SQLite WAL Append-Only Ledger)]
  API --> FB[Outcome Feedback] --> ATTR[SHAP Attribution] --> CAL[Beta/T/ACI Updates]
```

## Quick Start (Offline by Default)

### Option 1: Docker Compose
```bash
docker compose up --build
# Frontend War Room: http://localhost:3000
# Backend API Docs:  http://localhost:8000/docs
```

### Option 2: Local Dev
```bash
# Terminal 1 — Backend
cd backend
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.sim.reset_demo
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend
npm install
npm run dev
# Open http://localhost:5173
```

### Run Tests & Benchmarks
```bash
make test
make bench
make reset-demo
```

## 5 Interactive Demo Features
1. **Glass-Box Dual Pane**: Live `@xyflow/react` PROV-DM provenance graph (left) + 7-stage collapsible audit trace with JSON-LD export (right).
2. **Adversarial Conflict Injector**: One-click injection of a contradictory document; draws animated red `CONFLICTS_WITH` edges and triggers policy vetoes.
3. **What-If Missingness Simulator**: Toggles missing fields (`MISSING` ↔ `VERIFIED`) via `/counterfactual` without writing to the ledger.
4. **Closed-Loop 50-Case Outcome Replay**: Updates Beta source trust (`alpha += 1` / `beta += 2`), NLL temperature `T`, and Gibbs & Candès ACI `alpha_t`.
5. **Cryptographic Tamper Verifier**: Edit any digit in the exported trace JSON and click **Verify Integrity** to pinpoint the exact modified stage, list index, and field path.

## Documentation
- `docs/fixture_notes.md` — Synthetic fixture arithmetic and initial calibration setup.
- `docs/results.md` — Real measured verification and benchmark results (including honest reporting of missed targets).
- `docs/demo_script.md` — 3-minute pitch flow using live measured numbers.
