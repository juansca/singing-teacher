#!/usr/bin/env bash
# Levanta backend y frontend; Ctrl+C corta los dos.
set -euo pipefail
cd "$(dirname "$0")/.."
trap 'kill 0' EXIT
(cd backend && .venv/bin/uvicorn vocalcoach.api.app:app --port 8000) &
(cd frontend && npm run dev) &
wait
