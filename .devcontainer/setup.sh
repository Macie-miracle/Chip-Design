#!/usr/bin/env bash
# One-time setup for GitHub Codespaces / Dev Containers: ngspice, Python service, built UI.
set -euo pipefail
cd "$(dirname "$0")/.."
sudo apt-get update -y
sudo apt-get install -y --no-install-recommends ngspice
pip install --user -e "service[test]"
(cd ui && npm ci && npm run build)
echo "Setup done. The workbench starts on port 8765."
