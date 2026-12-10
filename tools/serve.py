#!/usr/bin/env python3
"""Lance Nabeul City dans ton navigateur : python tools/serve.py  (puis http://localhost:8000)"""
import functools, http.server, mimetypes, os, sys, threading, webbrowser

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("application/javascript", ".js")
# Clés personnelles : config/secrets.json -> web/config.local.js (fichier local, jamais envoyé sur GitHub)
import json
sec = os.path.join(os.path.dirname(ROOT), "config", "secrets.json")
# seules les clés faites pour être publiques partent dans le navigateur (jamais les clés de stockage R2)
PUBLIQUES = ("esri_api_key", "maptiler_key", "satellite_url", "mapillary_token")
cfg = {k: v for k, v in (json.load(open(sec, encoding="utf-8")) if os.path.exists(sec) else {}).items()
       if k in PUBLIQUES and v and "..." not in str(v)}
open(os.path.join(ROOT, "config.local.js"), "w", encoding="utf-8").write("window.NC_CONFIG = " + json.dumps(cfg) + ";\n")
print("Satellite :", "oui" if (cfg.get("esri_api_key") or cfg.get("maptiler_key")) else "non (clé absente)",
      "· Photos Mapillary :", "oui" if cfg.get("mapillary_token") else "non (jeton absent)")
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
url = f"http://localhost:{PORT}/"
print(f"Nabeul City tourne sur {url}  (Ctrl+C pour arrêter)")
threading.Timer(1.0, lambda: webbrowser.open(url)).start()
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
