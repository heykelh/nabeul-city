#!/usr/bin/env python3
"""Lance Nabeul City dans ton navigateur : python tools/serve.py  (puis http://localhost:8000)"""
import functools, http.server, mimetypes, os, sys, threading, webbrowser

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("application/javascript", ".js")
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
url = f"http://localhost:{PORT}/"
print(f"Nabeul City tourne sur {url}  (Ctrl+C pour arrêter)")
threading.Timer(1.0, lambda: webbrowser.open(url)).start()
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
