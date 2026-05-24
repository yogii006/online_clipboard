#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi

PORT="${PORT:-8080}"
exec .venv/bin/uvicorn backend.main:app --reload --host 0.0.0.0 --port "$PORT"
