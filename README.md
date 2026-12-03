# TrustChain AI — Self-Auditing Epistemic Decision Engine

Built for **SpectoV National Hackathon 2026 (AI Track — SNH-AI-05)**.

TrustChain AI is a deterministic-core, self-auditing decision engine where every decision carries a tamper-evident, 7-stage W3C PROV-DM JSON-LD audit trace, local CPU ONNX NLI (`DeBERTa-v3-base`) + tolerance conflict detection, calibrated conformal uncertainty, AST-safe policy enforcement, and closed-loop post-decision learning.

## Architecture

```mermaid
flowchart LR
  UI[React War Room] -- REST / WS --> API[FastAPI Gateway]
  API --> ORCH[LangGraph 8-Node Orchestrator]
  ORCH --> EXT[Extraction & SHA-256] --> GRAPH[PROV-DM Graph]
  ORCH --> NLI[ONNX NLI + Tolerance M2-M4]
  ORCH --> RSN[Reasoning & Logistic Scoring M6]
  ORCH --> UQ[Calibration, Conformal & MC Flip M5,M7-M15]
  ORCH --> POL[AST-Safe Policy Gate] --> VER[Verdict Engine]
  VER --> SEAL[RFC 8785 Merkle Seal] --> LEDGER[(SQLite WAL Append-Only Ledger)]
  API --> FB[Outcome Feedback] --> ATTR[SHAP Attribution] --> CAL[Beta/T/ACI Updates]
```

## Quick Start (Docker-Free Local Setup, Offline by Default)

### 1. Backend Setup & One-Time ONNX Model Export
**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install "onnxruntime>=1.18.0" "transformers>=4.45.0,<4.50.0" "optimum[onnxruntime]>=1.24.0,<2.0.0" sentencepiece "torch>=2.4,<2.7"
python scripts/download_nli_model.py
python -m app.sim.reset_demo
uvicorn app.main:app --reload --port 8000
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install "onnxruntime>=1.18.0" "transformers>=4.45.0,<4.50.0" "optimum[onnxruntime]>=1.24.0,<2.0.0" sentencepiece "torch>=2.4,<2.7"
python scripts/download_nli_model.py
python -m app.sim.reset_demo
uvicorn app.main:app --reload --port 8000
```

> `scripts/download_nli_model.py` exports `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` once into `backend/models/deberta-v3-onnx/`. After that, `NLIScorer` runs **100% offline** on CPU (`OFFLINE_MODE=true`), falling back to `heuristic` only if the local ONNX directory is absent.

### 2. Frontend Setup (Terminal 2)
```bash
cd frontend
npm install
npm run dev
# War Room UI: http://localhost:5173
# Backend Docs: http://localhost:8000/docs
```

### 3. Optional Online LLM Keys (Gemini / Groq)
TrustChain AI runs 100% offline by default (`OFFLINE_MODE=true`). To enable optional raw-text extraction (`gemini-2.5-flash`) or reasoning prose rewriting (`llama-3.3-70b-versatile`), copy `.env.example` to `backend/.env` and set:
```env
OFFLINE_MODE=false
GEMINI_API_KEY=your_gemini_api_key
GROQ_API_KEY=your_groq_api_key
```

### Run Tests & Benchmarks
```bash
# Inside backend/ with .venv active
pytest -v
python benchmarks/bench_nli_f1.py
python benchmarks/bench_latency.py
python -m app.sim.reset_demo
```

## 6 Interactive Demo Features
1. **Glass-Box Dual Pane**: Progressive `@xyflow/react` PROV-DM provenance graph with color legend (left) + `BaselineComparisonCard`, formatted verdict/conflict/policy badges, and 7-stage JSON-LD export (right).
2. **Custom Case Modal**: Live judge Q&A input for editing structured domain fields (`extraction_backend="manual"` offline) or pasting JSON/raw text.
3. **Adversarial Conflict Injector**: One-click injection of a contradictory document; draws animated red `CONFLICTS_WITH` edges and triggers policy vetoes.
4. **What-If Missingness Simulator**: Toggles missing fields (`MISSING` ↔ `VERIFIED`) via `/counterfactual` faithful to the active trace's claims without writing to the ledger.
5. **Closed-Loop 50-Case Outcome Replay**: Updates per-domain Beta source trust (`alpha += 1` / `beta += 2`), post-shrinkage NLL temperature `T`, and Gibbs & Candès ACI `alpha_t`.
6. **Cryptographic Tamper Verifier**: Edit any digit in the exported trace JSON and click **Verify Integrity** to pinpoint the exact modified stage, list index, and field path.

## Documentation
- `docs/fixture_notes.md` — Synthetic fixture arithmetic and initial calibration setup.
- `docs/results.md` — Real measured ONNX verification and benchmark results (including honest reporting of missed targets).
- `docs/demo_script.md` — 3-minute pitch flow using live measured numbers.
