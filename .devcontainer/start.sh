#!/usr/bin/env bash
# Start the workbench in the background on every container start (port 8765 is forwarded).
cd "$(dirname "$0")/../service"
if curl -sf http://127.0.0.1:8765/api/health >/dev/null; then exit 0; fi
setsid nohup python -m workbench serve --host 0.0.0.0 --port 8765 --data "$HOME/workbench-data" \
  > /tmp/workbench.log 2>&1 < /dev/null &
for _ in $(seq 50); do curl -sf http://127.0.0.1:8765/api/health >/dev/null && break; sleep 0.2; done
echo "Workbench running: open the Ports tab and click the globe icon on port 8765 (log: /tmp/workbench.log)."
