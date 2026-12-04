#!/usr/bin/env bash
# Service with reload on :8765 and Vite dev server on :5173.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
(cd "$root/service" && python -m uvicorn workbench.api:app --reload --port 8765) &
trap 'kill 0' EXIT
cd "$root/ui" && npm run dev
