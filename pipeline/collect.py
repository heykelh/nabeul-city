#!/usr/bin/env python3
"""
Nabeul City — étape 1 : COLLECTE des données ouvertes.

Télécharge pour la zone choisie (voir config/world.json) :
  - Overture Maps : bâtiments, rues, lieux, eau, mer, occupation du sol, végétation, murs…
  - Copernicus DEM 30 m : le relief
et range tout dans data/raw/<zone>/.

    python pipeline/collect.py --zone nabeul_city      (Nabeul + Hammamet, ~10-20 min)
    python pipeline/collect.py --zone nabeul           (Nabeul seule, ~3 min)
"""
import argparse, json, math, os, subprocess, sys, time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "config", "world.json"), encoding="utf-8"))
TYPES = ["building", "building_part", "place", "segment", "infrastructure", "land", "land_use", "land_cover", "water"]
DEM = "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif"


def step(t):
    print("\n" + "=" * 64 + f"\n {t}\n" + "=" * 64, flush=True)


def overture(bbox, out, force):
    step("1/2  Overture Maps")
    try:
        import overturemaps  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "overturemaps"], check=False)
    b = ",".join(str(v) for v in bbox)
    for t in TYPES:
        f = os.path.join(out, f"overture_{t}.geojson")
        if os.path.exists(f) and not force:
            print(f"  - {t:15s} déjà présent (--force pour retélécharger)")
            continue
        for essai in range(3):
            t0 = time.time()
            p = subprocess.run([sys.executable, "-m", "overturemaps", "download", f"--bbox={b}", "-f", "geojson",
                                f"--type={t}", "-o", f], capture_output=True, text=True)
            if p.returncode == 0 and os.path.exists(f):
                try:
                    n = len(json.load(open(f, encoding="utf-8")).get("features", []))
                except Exception:
                    n = "?"
                print(f"  - {t:15s} {n} objets  ({time.time() - t0:.0f} s)", flush=True)
                break
            print(f"  - {t:15s} essai {essai + 1}/3 raté : {(p.stderr.strip().splitlines() or ['?'])[-1][:110]}", flush=True)
            time.sleep(5)


def relief(bbox, out, force):
    step("2/2  Relief Copernicus DEM 30 m")
    f = os.path.join(out, "relief_copernicus_30m.tif")
    if os.path.exists(f) and not force:
        print("  déjà présent"); return
    try:
        import rasterio
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "rasterio"], check=False)
        import rasterio
    from rasterio.merge import merge
    w, s, e, n = bbox
    m = 0.01
    srcs = []
    for lat in range(math.floor(s - m), math.floor(n + m) + 1):
        for lon in range(math.floor(w - m), math.floor(e + m) + 1):
            url = DEM.format(ns="N" if lat >= 0 else "S", lat=abs(lat), ew="E" if lon >= 0 else "W", lon=abs(lon))
            srcs.append(rasterio.open("/vsicurl/" + url))
    arr, tr = merge(srcs, bounds=(w - m, s - m, e + m, n + m))
    prof = srcs[0].profile.copy()
    prof.update(width=arr.shape[2], height=arr.shape[1], transform=tr, driver="GTiff", tiled=False, compress="deflate")
    for k in ("blockxsize", "blockysize"):
        prof.pop(k, None)
    with rasterio.open(f, "w", **prof) as d:
        d.write(arr)
    print(f"  relief {arr.shape[2]}×{arr.shape[1]} px, altitude {arr.min():.0f} à {arr.max():.0f} m")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zone", default="nabeul_city", choices=CFG["zones"])
    ap.add_argument("--force", action="store_true", help="retélécharger même si les fichiers existent")
    a = ap.parse_args()
    bbox = CFG["zones"][a.zone]["bbox"]
    out = os.path.join(ROOT, "data", "raw", a.zone)
    os.makedirs(out, exist_ok=True)
    print(f"Zone {a.zone} : {CFG['zones'][a.zone]['label']}\n  bbox {bbox}\n  -> {out}")
    overture(bbox, out, a.force)
    relief(bbox, out, a.force)
    print("\nCollecte terminée. Étape suivante : python pipeline/build.py --zone " + a.zone)


if __name__ == "__main__":
    main()
