#!/usr/bin/env bash
# Build the browser edition: the normal UI plus a runtime that runs the Python service in
# Pyodide and ngspice as WebAssembly, so the whole workbench works from a static web host.
#   scripts/build_web.sh [OUT_DIR]      (default: build/web)
# Needs Node 18+, npm, curl, python3, zip. Downloads Pyodide and eecircuit-engine once into build/cache.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/build/web}"
CACHE="$ROOT/build/cache"
PYODIDE_VERSION=314.0.8
EECIRCUIT_VERSION=1.9.0
MULTIPART_VERSION=0.0.34
# Wheels from the Pyodide distribution that the service needs (FastAPI, Starlette, pydantic and deps).
WHEELS=(
  fastapi-0.136.1-py3-none-any.whl starlette-1.0.0-py3-none-any.whl anyio-4.13.0-py3-none-any.whl
  sniffio-1.3.1-py3-none-any.whl idna-3.11-py3-none-any.whl typing_extensions-4.15.0-py3-none-any.whl
  pydantic-2.12.5-py3-none-any.whl pydantic_core-2.41.5-cp314-cp314-pyemscripten_2026_0_wasm32.whl
  annotated_types-0.7.0-py3-none-any.whl annotated_doc-0.0.4-py3-none-any.whl typing_inspection-0.4.2-py3-none-any.whl
)
CORE=(pyodide.mjs pyodide.asm.mjs pyodide.asm.wasm python_stdlib.zip pyodide-lock.json)
SERVED=(pyodide.mjs pyodide.asm.mjs pyodide.asm.wasm pyodide-lock.json)   # the rest goes into bundle.json

mkdir -p "$CACHE"
PYO="$CACHE/pyodide-$PYODIDE_VERSION"
if [ ! -f "$PYO/.done" ]; then
  echo "Downloading Pyodide $PYODIDE_VERSION (about 340 MB, once)…"
  curl -fL -o "$CACHE/pyodide.tar.bz2" "https://github.com/pyodide/pyodide/releases/download/$PYODIDE_VERSION/pyodide-$PYODIDE_VERSION.tar.bz2"
  mkdir -p "$PYO"
  tar xjf "$CACHE/pyodide.tar.bz2" -C "$PYO" --strip-components=1 $(for f in "${CORE[@]}" "${WHEELS[@]}"; do echo "pyodide/$f"; done)
  rm "$CACHE/pyodide.tar.bz2"
  touch "$PYO/.done"
fi
MP="$CACHE/python_multipart-$MULTIPART_VERSION-py3-none-any.whl"
[ -f "$MP" ] || (cd "$CACHE" && curl -fsSL -o "$MP" "$(curl -fsSL https://pypi.org/pypi/python-multipart/$MULTIPART_VERSION/json | python3 -c 'import json,sys;print([u["url"] for u in json.load(sys.stdin)["urls"] if u["filename"].endswith(".whl")][0])')")
EE="$CACHE/eecircuit-engine-$EECIRCUIT_VERSION.mjs"
if [ ! -f "$EE" ]; then
  (cd "$CACHE" && npm pack "eecircuit-engine@$EECIRCUIT_VERSION" --silent >/dev/null && tar xzf "eecircuit-engine-$EECIRCUIT_VERSION.tgz" package/dist/eecircuit-engine.mjs package/LICENSE \
    && mv package/dist/eecircuit-engine.mjs "$EE" && mv package/LICENSE "$CACHE/eecircuit-engine.LICENSE" && rm -rf package "eecircuit-engine-$EECIRCUIT_VERSION.tgz")
fi

echo "Building the UI…"
(cd "$ROOT/ui" && { [ -d node_modules ] || npm ci --silent; } && npx tsc --noEmit && npx vite build --base ./ --outDir "$OUT" --emptyOutDir)

RT="$OUT/runtime"
mkdir -p "$RT/pyodide"
for f in "${SERVED[@]}"; do cp "$PYO/$f" "$RT/pyodide/"; done
# The engine embeds its WebAssembly as a data: URL; strict content security policies block
# fetching that, so ship it as a separate eecircuit-engine.wasm next to the script.
python3 - "$EE" "$RT" <<'PY'
import base64, re, sys
src, rt = sys.argv[1:]
s = open(src).read()
blobs = re.findall(r'"data:application/wasm;base64,([A-Za-z0-9+/=]+)"', s)
assert blobs and len(set(blobs)) == 1, "unexpected eecircuit-engine layout"
open(f"{rt}/eecircuit-engine.wasm", "wb").write(base64.b64decode(blobs[0]))
open(f"{rt}/eecircuit-engine.mjs", "w").write(s.replace(f'"data:application/wasm;base64,{blobs[0]}"', '"./eecircuit-engine.wasm"'))
PY
cp "$CACHE/eecircuit-engine.LICENSE" "$RT/eecircuit-engine.LICENSE.txt"
cp "$ROOT"/web/{host.js,py-worker.mjs,spice-worker.mjs,spice-core.mjs} "$RT/"
TMP="$(mktemp -d)"
cp -r "$ROOT/service/workbench" "$TMP/workbench"
cp "$ROOT/web/wbweb.py" "$TMP/"
find "$TMP" -name __pycache__ -prune -exec rm -rf {} +
(cd "$TMP" && zip -qr "$TMP/workbench.zip" workbench wbweb.py)
NG_VER="ngspice-45.2"  # the ngspice release inside eecircuit-engine 1.9.0 (its start-up banner)
python3 - "$RT" "${NG_VER:-ngspice}" "$EECIRCUIT_VERSION" "$PYODIDE_VERSION" "$PYO" "$MP" "$TMP/workbench.zip" "${WHEELS[@]}" <<'PY'
import base64, json, os, sys
rt, ng, ee, pyo, pyo_dir, mp, wb_zip, *wheels = sys.argv[1:]
files = {w: os.path.join(pyo_dir, w) for w in wheels}
files[os.path.basename(mp)] = mp
files["python_stdlib.zip"] = os.path.join(pyo_dir, "python_stdlib.zip")
files["workbench.zip"] = wb_zip
json.dump({k: base64.b64encode(open(v, "rb").read()).decode() for k, v in files.items()}, open(f"{rt}/bundle.json", "w"))
json.dump({"bundle": "bundle.json", "wheels": wheels + [os.path.basename(mp)],
           "engine": {"version": f"{ng} (WebAssembly)",
                      "build": {"engine": f"eecircuit-engine {ee}", "python_runtime": f"Pyodide {pyo}"}}},
          open(f"{rt}/manifest.json", "w"), indent=1)
PY
rm -rf "$TMP"
# Load the runtime before the app so the first API call is already answered in the page.
python3 - "$OUT/index.html" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
tag = '<script src="./runtime/host.js"></script>'
if tag not in s:
    s = s.replace("<head>", "<head>\n    " + tag, 1)
meta = ('<meta name="claude:search" content="Circuit design and simulation workbench that runs entirely in the browser. '
        'Draw schematics, run ngspice DC, AC, transient and operating-point analyses, read plots and measurements, browse '
        'an engineering hardware library and lay out an Arduino Leonardo board and PCB." />')
if "claude:search" not in s:
    s = s.replace("</title>", "</title>\n    " + meta, 1)
open(p, "w").write(s)
PY
touch "$OUT/.nojekyll"
du -sh "$OUT"
echo "Browser edition built in $OUT. Serve it with any static web server, e.g. python3 -m http.server -d $OUT"
