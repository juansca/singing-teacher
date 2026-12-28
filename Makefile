.PHONY: setup voice melody backend frontend dev test eval eval-llm docker

PY := backend/.venv/bin/python

setup: ## instala dependencias de backend y frontend
	./scripts/setup.sh

voice: ## instala la voz local del profesor (Piper + Whisper, ~600 MB en data/models)
	./scripts/setup_voice.sh

melody: ## instala la extracción de melodía desde el audio de una canción (Demucs + SwiftF0, trae PyTorch)
	uv pip install --python $(PY) -e 'backend[dev,melody]' || $(PY) -m pip install -e 'backend[dev,melody]'

backend: ## API en http://localhost:8000 (docs en /docs)
	cd backend && .venv/bin/uvicorn vocalcoach.api.app:app --reload --port 8000

frontend: ## interfaz en http://localhost:3000
	cd frontend && npm run dev

dev: ## backend + frontend juntos
	./scripts/dev.sh

test: ## tests automáticos (motor acústico, API, agente con modelo simulado)
	cd backend && .venv/bin/python -m pytest -q

eval: ## escenarios del profesor en modo básico (sin red)
	cd backend && .venv/bin/python -m evals.teacher_eval --show

eval-llm: ## los mismos escenarios con el LLM real (requiere ANTHROPIC_API_KEY)
	cd backend && .venv/bin/python -m evals.teacher_eval --mode llm --show

docker: ## todo en contenedores
	docker compose up --build
