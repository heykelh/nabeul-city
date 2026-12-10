"""
Hauteurs réelles des bâtiments : Google Open Buildings 2.5D Temporal (2023).

Raster de hauteur des bâtiments estimée par IA depuis Sentinel-2, résolution effective ~4 m,
licence CC BY 4.0 / ODbL. Couvre l'Afrique, donc la Tunisie.

Les URL des tuiles qui couvrent Nabeul et Hammamet (cellules S2 1302c et 12fd4) sont dans
config/openbuildings_2023.txt (liste issue du dépôt saiga143/google-2.5d-bulk-download, MIT).
GDAL ne lit que l'en-tête puis la fenêtre utile de chaque tuile : quelques dizaines de Mo au total.

Sortie : data/raw/<zone>/hauteurs_openbuildings.tif  (UTM 32N, 4 m, hauteur en décimètres, uint16)

    python pipeline/heights.py --zone nabeul_city
"""
import argparse, json, math, os, sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "config", "world.json"), encoding="utf-8"))
RES = 4.0
DST_CRS = "EPSG:32632"


def height_band(src):
    """Trouve la bande « building_height » (par sa description, sinon par ses valeurs)."""
    for i, d in enumerate(src.descriptions or (), start=1):
        if d and "height" in d.lower():
            return i
    if src.count == 1:
        return 1
    if src.count >= 2:
        return 2   # ordre publié : fractional_count, building_height, building_presence
    return 1


def run(zone, force=False):
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject, transform_bounds
    from rasterio.transform import from_origin

    bbox = CFG["zones"][zone]["bbox"]
    out_dir = os.path.join(ROOT, "data", "raw", zone)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "hauteurs_openbuildings.tif")
    if os.path.exists(out) and not force:
        print("  déjà présent"); return out

    urls = [u.strip() for u in open(os.path.join(ROOT, "config", "openbuildings_2023.txt")) if u.strip()]
    x0, y0, x1, y1 = transform_bounds("EPSG:4326", DST_CRS, *bbox, densify_pts=21)
    W, H = int(math.ceil((x1 - x0) / RES)), int(math.ceil((y1 - y0) / RES))
    dst_tr = from_origin(x0, y1, RES, RES)
    dst = np.zeros((H, W), np.float32)
    used = 0
    env = rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                       GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2")
    with env:
        for k, url in enumerate(urls, 1):
            local = os.path.join(ROOT, "data", "openbuildings", os.path.basename(url))
            path = local if os.path.exists(local) else "/vsicurl/" + url
            try:
                src = None
                for lvl in (2, 1, 0):    # aperçus internes (4 m, 2 m, 1 m) : bien moins de données à lire qu'à 0,5 m
                    try:
                        src = rasterio.open(path, OVERVIEW_LEVEL=lvl); break
                    except Exception:
                        pass
                if src is None:
                    src = rasterio.open(path)
                with src:
                    tb = transform_bounds(src.crs, DST_CRS, *src.bounds)
                    if tb[0] > x1 or tb[2] < x0 or tb[1] > y1 or tb[3] < y0:
                        print(f"  [{k}/{len(urls)}] hors zone", end="\r"); continue
                    b = height_band(src)
                    tmp = np.zeros_like(dst)
                    reproject(rasterio.band(src, b), tmp, dst_transform=dst_tr, dst_crs=DST_CRS,
                              resampling=Resampling.max, dst_nodata=0)
                    np.maximum(dst, np.nan_to_num(tmp), out=dst)
                    used += 1
                    print(f"  [{k}/{len(urls)}] tuile utilisée ({used})          ", end="\r")
            except Exception as e:
                print(f"\n  [{k}/{len(urls)}] échec : {e}")
    print()
    if not used:
        print("  aucune tuile lue : les bâtiments garderont les hauteurs estimées"); return None
    dm = np.clip(dst * 10, 0, 65000).astype(np.uint16)
    prof = dict(driver="GTiff", width=W, height=H, count=1, dtype="uint16", crs=DST_CRS,
                transform=dst_tr, compress="deflate", tiled=True, nodata=0)
    with rasterio.open(out, "w", **prof) as d:
        d.write(dm, 1)
        d.set_band_description(1, "hauteur_dm")
    bat = dst[dst > 1]
    print(f"  {used} tuiles, {bat.size} pixels bâtis, hauteur médiane {np.median(bat) if bat.size else 0:.1f} m")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zone", default="nabeul_city", choices=CFG["zones"])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    print("Hauteurs Open Buildings 2.5D -> zone", a.zone)
    run(a.zone, a.force)
