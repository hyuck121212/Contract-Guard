#!/usr/bin/env bash
# macOS·Linux: python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && (cd frontend && npm ci && npm run build) 후 실행
cd "$(dirname "$0")" && PYTHONUTF8=1 PYTHONPATH=backend exec .venv/bin/python -m contract_guard.api
