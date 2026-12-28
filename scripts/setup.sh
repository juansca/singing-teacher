#!/usr/bin/env bash
# Instala el backend (Python ≥ 3.11) y el frontend (Node ≥ 20).
set -euo pipefail
cd "$(dirname "$0")/.."

if command -v uv >/dev/null 2>&1; then
  uv venv --python 3.12 backend/.venv
  uv pip install --python backend/.venv/bin/python -e 'backend[dev]'
else
  PYTHON=""
  for c in python3.13 python3.12 python3.11; do
    if command -v "$c" >/dev/null 2>&1; then PYTHON="$c"; break; fi
  done
  if [ -z "$PYTHON" ]; then
    echo "Hace falta Python 3.11 o superior. Lo más simple: 'brew install uv' y volver a correr este script." >&2
    exit 1
  fi
  "$PYTHON" -m venv backend/.venv
  backend/.venv/bin/pip install -e 'backend[dev]'
fi

(cd frontend && npm install)
[ -f .env ] || cp .env.example .env
echo "Listo. 'make dev' levanta la aplicación en http://localhost:3000"
