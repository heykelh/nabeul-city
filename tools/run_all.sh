#!/usr/bin/env bash
# Nabeul City : tout d'un coup. Usage : ./tools/run_all.sh [zone]   (zone par défaut : nabeul_city)
set -e
cd "$(dirname "$0")/.."
ZONE="${1:-nabeul_city}"
python3 -m pip install -q -r requirements.txt
python3 pipeline/collect.py --zone "$ZONE"
command -v npm >/dev/null && [ ! -x node_modules/.bin/gltfpack ] && npm install --no-audit --no-fund --silent || true
python3 tools/make_facades.py
python3 tools/make_monuments.py
python3 tools/make_props.py
python3 pipeline/build.py --zone "$ZONE"
python3 tools/serve.py
