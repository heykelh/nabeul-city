#!/usr/bin/env bash
# Nabeul City : mise à jour rapide (ni réinstallation ni retéléchargement). Usage : tools/maj.sh [zone]
set -e
cd "$(dirname "$0")/.."
ZONE="${1:-nabeul_city}"
command -v npm >/dev/null && [ ! -x node_modules/.bin/gltfpack ] && npm install --no-audit --no-fund --silent || true
python3 tools/make_facades.py
python3 tools/make_monuments.py
python3 tools/make_props.py
python3 pipeline/build.py --zone "$ZONE"
python3 tools/serve.py
