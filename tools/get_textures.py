"""
Remplace les textures dessinées par programme par de vraies textures photo libres (CC0, Poly Haven),
avec leur relief (normal map). À lancer une fois, sur ta machine (il faut internet) :

    python tools/get_textures.py

Les couleurs restent celles du jeu (satellite, palette) : la photo donne le grain et le relief.
Pour revenir aux textures dessinées : python tools/make_textures.py
"""
import io
import json
import os
import urllib.request

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "assets", "textures")
API = "https://api.polyhaven.com"
UA = {"User-Agent": "NabeulCity/1.0 (jeu perso)"}

# texture du jeu -> mots-clés recherchés dans les noms Poly Haven, par ordre de préférence
WANT = {
    "asphalte": ["asphalt_02", "asphalt", "road"],
    "paves": ["cobblestone_floor", "patterned_paving", "paving", "cobblestone"],
    "galets": ["gravel", "pebble", "river_pebbles"],
    "terre": ["dry_ground", "brown_mud", "ground", "dirt"],
    "sable": ["coast_sand", "sand"],
    "herbe": ["grass", "aerial_grass"],
    "chaux": ["white_plaster", "plaster", "painted_plaster", "stucco"],
    "toit": ["concrete_floor", "concrete"],
}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def main():
    print("Liste des textures Poly Haven…")
    assets = json.loads(get(f"{API}/assets?t=textures"))
    ids = sorted(assets)
    licence = []
    for name, keys in WANT.items():
        pick = None
        for k in keys:
            cand = [i for i in ids if i == k] or [i for i in ids if k in i]
            if cand:
                pick = cand[0]; break
        if not pick:
            print(f"  {name:9s} : rien trouvé, texture dessinée conservée"); continue
        try:
            files = json.loads(get(f"{API}/files/{pick}"))
            diff = Image.open(io.BytesIO(get(files["Diffuse"]["1k"]["jpg"]["url"]))).convert("RGB").resize((512, 512), Image.LANCZOS)
            nor = Image.open(io.BytesIO(get(files["nor_gl"]["1k"]["jpg"]["url"]))).convert("RGB").resize((512, 512), Image.LANCZOS)
        except Exception as e:
            print(f"  {name:9s} : échec ({e}), texture dessinée conservée"); continue
        # niveau de gris centré sur la luminosité de la texture d'origine du jeu (le shader l'utilise comme grain)
        ref = os.path.join(OUT, name + ".png")
        target = float(np.asarray(Image.open(ref).convert("L")).mean()) if os.path.exists(ref) else 200.0
        g = np.asarray(diff.convert("L")).astype(np.float32)
        g = (g - g.mean()) * 0.9 + target
        rgb = np.repeat(np.clip(g, 0, 255).astype(np.uint8)[..., None], 3, axis=2)
        Image.fromarray(rgb).save(ref)
        nor.save(os.path.join(OUT, name + "_n.png"))
        licence.append(f"- {name} : Poly Haven « {pick} » (CC0) https://polyhaven.com/a/{pick}")
        print(f"  {name:9s} : {pick}")
    if licence:
        with open(os.path.join(OUT, "SOURCES_PHOTO.md"), "w", encoding="utf-8") as f:
            f.write("# Textures photo (CC0, Poly Haven)\n\n" + "\n".join(licence) + "\n")
    print("Terminé. Recharge le jeu (Ctrl+F5) : pas besoin de reconstruire la carte.")


if __name__ == "__main__":
    main()
