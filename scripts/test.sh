#!/usr/bin/env bash
# Full verification: service tests, UI typecheck/build, browser end-to-end RC test.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root/service" && python -m pytest -q
cd "$root/ui" && npm run build
data="$(mktemp -d)"
(cd "$root/service" && MWB_DATA="$data" python -m workbench serve --port 8799 >"$data/serve.log" 2>&1) &
pid=$!
trap 'kill $pid 2>/dev/null || true' EXIT
for _ in $(seq 50); do curl -sf http://127.0.0.1:8799/api/health >/dev/null && break; sleep 0.2; done
cd "$root/ui" && node e2e/rc-ui.mjs http://127.0.0.1:8799 "${SCREENSHOTS:-}"
node e2e/library-ui.mjs http://127.0.0.1:8799 "${SCREENSHOTS:-}"
node e2e/leonardo-ui.mjs http://127.0.0.1:8799 "${SCREENSHOTS:-}"
