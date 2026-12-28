#!/usr/bin/env bash
# Instala la voz local: dependencias opcionales + descarga de modelos a data/models.
set -euo pipefail
cd "$(dirname "$0")/.."
if command -v uv >/dev/null 2>&1; then
  uv pip install --python backend/.venv/bin/python -e 'backend[dev,voice]'
else
  backend/.venv/bin/pip install -e 'backend[dev,voice]'
fi
cd backend && .venv/bin/python -m vocalcoach.voice.setup "$@"
echo "Listo. Reiniciá el backend para que cargue la voz."
