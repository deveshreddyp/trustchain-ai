.PHONY: dev dev-backend dev-frontend test bench reset-demo models lint

dev-backend:
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm run dev

dev:
	@echo "Run 'make dev-backend' and 'make dev-frontend' in two terminals, or 'docker compose up --build'."

test:
	cd backend && pytest -v

bench:
	cd backend && python benchmarks/bench_nli_f1.py && python benchmarks/bench_latency.py

reset-demo:
	cd backend && python -m app.sim.reset_demo

models:
	cd backend && python -c "from transformers import AutoTokenizer, AutoModelForSequenceClassification; m='MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli'; AutoTokenizer.from_pretrained(m, cache_dir='./models'); AutoModelForSequenceClassification.from_pretrained(m, cache_dir='./models'); print('Model cached in backend/models')"

lint:
	cd backend && ruff check app tests && mypy app
	cd frontend && npx tsc --noEmit
