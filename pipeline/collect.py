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

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "config", "world.json"), encoding="utf-8"))
TYPES = ["building", "building_part", "place", "segment", "infrastructure", "land", "land_use", "land_cover", "water", "division_area", "address"]
# FABDEM : Copernicus sans bâtiments ni arbres (terrain nu), CC BY-NC-SA 4.0, usage non commercial seulement.
# Archives de 10° x 10° ; GDAL lit juste la tuile 1° utile à l'intérieur du zip, sans tout télécharger.
FABDEM = "https://data.bris.ac.uk/datasets/25wfy0f9ukoge2gs7a5mqpq2j7/{ns}{la10:02d}{ew}{lo10:03d}-{ns2}{la10b:02d}{ew2}{lo10b:03d}_FABDEM_V1-0.zip"
DEM = "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif"


def step(t):
    print("\n" + "=" * 64 + f"\n {t}\n" + "=" * 64, flush=True)


def overture(bbox, out, force):
    step("1/3  Overture Maps")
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
    step("2/3  Relief Copernicus DEM 30 m")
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


def secrets():
    """clés personnelles (jamais versionnées) : config/secrets.json, voir config/secrets.example.json"""
    f = os.path.join(ROOT, "config", "secrets.json")
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}


def mapillary(bbox, out, token, force):
    """Objets réels détectés par Mapillary sur ses photos de rue (lampadaires, panneaux, bancs, enseignes…).
    L'API n'accepte que des zones < 0,01° de côté : on découpe en carrés de 0,005°."""
    step("3/3  Mapillary : mobilier urbain réel")
    f = os.path.join(out, "mapillary_map_features.geojson")
    if not token:
        print("  ignoré : pas de jeton Mapillary (voir config/secrets.example.json)")
        return
    if os.path.exists(f) and not force:
        print("  déjà présent"); return
    import urllib.parse, urllib.request
    w, s, e, n = bbox
    STEP = 0.005
    cells = [(x, y) for x in np.arange(w, e, STEP) for y in np.arange(s, n, STEP)]
    feats, seen, errs = [], set(), 0
    for k, (x, y) in enumerate(cells, 1):
        sub = f"{x:.5f},{y:.5f},{min(x + STEP, e):.5f},{min(y + STEP, n):.5f}"
        url = "https://graph.mapillary.com/map_features?" + urllib.parse.urlencode(
            {"access_token": token, "fields": "id,object_value,geometry,first_seen_at,last_seen_at", "bbox": sub, "limit": 2000})
        for essai in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nabeul-city"}), timeout=60) as r:
                    data = json.loads(r.read())["data"]
                for d in data:
                    if d["id"] not in seen:
                        seen.add(d["id"])
                        feats.append({"type": "Feature", "geometry": d["geometry"],
                                      "properties": {"id": d["id"], "objet": d.get("object_value"),
                                                     "vu_de": d.get("first_seen_at"), "vu_jusqu_a": d.get("last_seen_at")}})
                break
            except Exception as ex:
                if essai == 2:
                    errs += 1
                time.sleep(2 * (essai + 1))
        print(f"\r  carré {k}/{len(cells)} · {len(feats)} objets", end="", flush=True)
    print()
    json.dump({"type": "FeatureCollection", "features": feats}, open(f, "w", encoding="utf-8"))
    from collections import Counter
    top = Counter(ft["properties"]["objet"].split("--")[0] + "--" + ft["properties"]["objet"].split("--")[1]
                  for ft in feats if ft["properties"]["objet"] and "--" in ft["properties"]["objet"]).most_common(8)
    print(f"  {len(feats)} objets réels ({errs} carrés en erreur) ; les plus fréquents : {top}")


def fabdem(bbox, out, force):
    step("2b   Relief terrain nu FABDEM 30 m (sans toits ni arbres)")
    f = os.path.join(out, "relief_fabdem_30m.tif")
    if os.path.exists(f) and not force:
        print("  déjà présent"); return
    import rasterio
    from rasterio.merge import merge
    w, s, e, n = bbox
    m = 0.01
    srcs = []
    for lat in range(math.floor(s - m), math.floor(n + m) + 1):
        for lon in range(math.floor(w - m), math.floor(e + m) + 1):
            la10, lo10 = math.floor(lat / 10) * 10, math.floor(lon / 10) * 10
            c = lambda v, p, q: (p if v >= 0 else q)
            name = f"{c(lat,'N','S')}{abs(lat):02d}{c(lon,'E','W')}{abs(lon):03d}_FABDEM_V1-0.tif"
            local = os.path.join(ROOT, "data", "fabdem", name)
            if os.path.exists(local):
                srcs.append(rasterio.open(local)); continue
            url = FABDEM.format(ns=c(la10,'N','S'), la10=abs(la10), ew=c(lo10,'E','W'), lo10=abs(lo10),
                                ns2=c(la10+10,'N','S'), la10b=abs(la10+10), ew2=c(lo10+10,'E','W'), lo10b=abs(lo10+10))
            srcs.append(rasterio.open(f"/vsizip//vsicurl/{url}/{name}"))
    arr, tr = merge(srcs, bounds=(w - m, s - m, e + m, n + m))
    prof = srcs[0].profile.copy()
    prof.update(width=arr.shape[2], height=arr.shape[1], transform=tr, driver="GTiff", tiled=False, compress="deflate")
    for k in ("blockxsize", "blockysize"):
        prof.pop(k, None)
    with rasterio.open(f, "w", **prof) as d:
        d.write(arr)
    print(f"  terrain nu {arr.shape[2]}×{arr.shape[1]} px, altitude {arr.min():.0f} à {arr.max():.0f} m")


OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]


def osm_lieux(bbox, out, force):
    """OpenStreetMap (ODbL) : toutes les mosquées et minarets cartographiés, monuments, fontaines, statues, musées,
    sites historiques, points de vue — avec leur forme exacte quand elle est dessinée."""
    step("4    OpenStreetMap : mosquées, minarets, monuments et lieux remarquables")
    f = os.path.join(out, "osm_lieux.json")
    if os.path.exists(f) and not force:
        print("  déjà présent"); return
    import urllib.parse, urllib.request
    w, s_, e, n = bbox
    bb = f"{s_},{w},{n},{e}"
    q = f"""[out:json][timeout:180];
(
  nwr["amenity"="place_of_worship"]({bb});
  nwr["building"~"^(mosque|church|synagogue|religious)$"]({bb});
  nwr["man_made"~"^(minaret|tower|lighthouse|water_tower)$"]({bb});
  nwr["tower:type"="minaret"]({bb});
  nwr["historic"]({bb});
  nwr["tourism"~"^(attraction|museum|viewpoint|artwork|gallery)$"]({bb});
  nwr["amenity"~"^(fountain|marketplace|townhall|clock)$"]({bb});
  nwr["memorial"]({bb});
  nwr["leisure"~"^(park|garden|stadium|marina)$"]["name"]({bb});
  nwr["shop"="mall"]({bb});
  node["place"~"^(suburb|neighbourhood|quarter|village|town|hamlet|city_block)$"]({bb});
  way["place"~"^(suburb|neighbourhood|quarter)$"]({bb});
  relation["boundary"="administrative"]["admin_level"~"^(7|8|9|10)$"]({bb});
  way["power"="line"]({bb});
  way["junction"~"^(roundabout|circular)$"]({bb});
);
out tags geom;"""
    data = urllib.parse.urlencode({"data": q}).encode()
    for url in OVERPASS:
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "NabeulCity/1.0 (jeu perso)"})
            with urllib.request.urlopen(req, timeout=240) as r:
                js = json.loads(r.read())
            json.dump(js, open(f, "w", encoding="utf-8"), ensure_ascii=False)
            el = js.get("elements", [])
            mosq = sum(1 for x in el if (x.get("tags") or {}).get("religion") == "muslim" or (x.get("tags") or {}).get("building") == "mosque")
            mina = sum(1 for x in el if (x.get("tags") or {}).get("man_made") == "minaret" or (x.get("tags") or {}).get("tower:type") == "minaret")
            print(f"  {len(el)} éléments : {mosq} mosquées, {mina} minarets cartographiés ({url.split('/')[2]})")
            return
        except Exception as ex:
            print(f"  {url.split('/')[2]} : échec ({ex}), essai suivant…")
    print("  OpenStreetMap indisponible pour l'instant : relance plus tard (le reste fonctionne sans).")


def rues_cachees(bbox, out, token, force):
    """Rues absentes des cartes (OSM / Overture) :
    1) Microsoft ML Road Detections : routes repérées par IA sur les images aériennes Bing / Maxar (ODbL),
       version GeoParquet par pays publiée sur source.coop ;
    2) traces des photos Mapillary (réseau participatif de photos de rue, CC BY-SA) : chaque séquence de photos
       suit une rue ou une ruelle réellement parcourue, à pied, à vélo ou en voiture.
    Le tri (garder seulement ce qui n'est pas déjà sur la carte) se fait dans build.py."""
    step("5    Rues absentes des cartes : Microsoft ML Roads + traces Mapillary")
    f = os.path.join(out, "rues_cachees.geojson")
    if os.path.exists(f) and not force:
        print("  déjà présent"); return
    import urllib.parse, urllib.request
    w, s_, e, n = bbox
    feats = []
    # --- 1) Microsoft ML Roads (Tunisie)
    try:
        pq = os.path.join(out, "ms_roads_TUN.parquet")
        if not os.path.exists(pq):
            url = "https://data.source.coop/nlebovits/microsoft-ml-road-detections/road-detections/by_country/country=TUN/TUN.parquet"
            print("  téléchargement Microsoft ML Roads (Tunisie, une seule fois)…")
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "NabeulCity/1.0"}), timeout=600) as r, \
                    open(pq + ".part", "wb") as fo:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    fo.write(b)
            os.replace(pq + ".part", pq)
        try:
            import pyarrow.parquet as papq
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyarrow"], check=False)
            import pyarrow.parquet as papq
        import shapely
        from shapely.geometry import box as sbox, mapping
        zone = sbox(w, s_, e, n)
        pf = papq.ParquetFile(pq)
        kept = 0
        for rg in range(pf.num_row_groups):
            t = pf.read_row_group(rg)
            cols = t.column_names
            if "bbox" in cols:                      # saute vite les lignes hors zone grâce à la colonne bbox
                bb = t.column("bbox").to_pylist()
                keep = [i for i, b in enumerate(bb) if b and b.get("xmax", 1e9) >= w and b.get("xmin", -1e9) <= e
                        and b.get("ymax", 1e9) >= s_ and b.get("ymin", -1e9) <= n]
                if not keep:
                    continue
                t = t.take(keep)
            geoms = shapely.from_wkb(t.column("geometry").to_pylist())
            wid = t.column("width_meters").to_pylist() if "width_meters" in cols else [None] * len(geoms)
            for g, wd in zip(geoms, wid):
                if g is not None and g.intersects(zone):
                    feats.append({"type": "Feature", "geometry": mapping(g), "properties": {"source": "microsoft", "largeur": wd}})
                    kept += 1
        print(f"  Microsoft ML Roads : {kept} tronçons dans la zone")
    except Exception as ex:
        print(f"  Microsoft ML Roads indisponible ({ex}) : on continue sans")
    # --- 2) traces Mapillary
    if token:
        STEP = 0.005
        cells = [(x, y) for x in np.arange(w, e, STEP) for y in np.arange(s_, n, STEP)]
        pts = {}
        for k, (x, y) in enumerate(cells, 1):
            sub = f"{x:.5f},{y:.5f},{min(x + STEP, e):.5f},{min(y + STEP, n):.5f}"
            url = "https://graph.mapillary.com/images?" + urllib.parse.urlencode(
                {"access_token": token, "fields": "id,geometry,sequence,captured_at", "bbox": sub, "limit": 2000})
            for essai in range(3):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nabeul-city"}), timeout=60) as r:
                        for d in json.loads(r.read()).get("data", []):
                            if d.get("sequence") and d.get("geometry"):
                                pts.setdefault(d["sequence"], {})[d["id"]] = (d.get("captured_at") or 0, *d["geometry"]["coordinates"][:2])
                    break
                except Exception:
                    time.sleep(2 * (essai + 1))
            print(f"\r  traces Mapillary : carré {k}/{len(cells)} · {len(pts)} séquences", end="", flush=True)
        print()
        n_tr = 0
        for seq, d in pts.items():
            arr = sorted(d.values())
            cur = []
            for i, (tms, lo, la) in enumerate(arr):
                if cur:
                    pt, plo, pla = cur[-1]
                    dist = math.hypot((lo - plo) * 111320 * math.cos(math.radians(la)), (la - pla) * 110574)
                    if dist > 45 or (tms - pt) > 60000:      # trou dans la séquence : on coupe
                        if len(cur) > 2:
                            feats.append(_trace(cur, seq)); n_tr += 1
                        cur = []
                cur.append((tms, lo, la))
            if len(cur) > 2:
                feats.append(_trace(cur, seq)); n_tr += 1
        print(f"  {n_tr} traces de photos de rue")
    else:
        print("  traces Mapillary ignorées : pas de jeton")
    json.dump({"type": "FeatureCollection", "features": feats}, open(f, "w", encoding="utf-8"))


def _trace(cur, seq):
    dur = max(1.0, (cur[-1][0] - cur[0][0]) / 1000)
    L = sum(math.hypot((cur[i][1] - cur[i - 1][1]) * 111320 * math.cos(math.radians(cur[i][2])), (cur[i][2] - cur[i - 1][2]) * 110574)
            for i in range(1, len(cur)))
    return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[lo, la] for _, lo, la in cur]},
            "properties": {"source": "mapillary", "sequence": seq, "vitesse_ms": round(L / dur, 2)}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zone", default="nabeul_city", choices=CFG["zones"])
    ap.add_argument("--force", action="store_true", help="retélécharger même si les fichiers existent")
    ap.add_argument("--mapillary", default=None, help="jeton Mapillary (sinon lu dans config/secrets.json)")
    a = ap.parse_args()
    bbox = CFG["zones"][a.zone]["bbox"]
    out = os.path.join(ROOT, "data", "raw", a.zone)
    os.makedirs(out, exist_ok=True)
    print(f"Zone {a.zone} : {CFG['zones'][a.zone]['label']}\n  bbox {bbox}\n  -> {out}")
    overture(bbox, out, a.force)
    relief(bbox, out, a.force)
    try:
        fabdem(bbox, out, a.force)
    except Exception as ex:
        print(f"  FABDEM indisponible ({ex}) : on garde Copernicus. Voir README, section relief.")
    step("2c   Hauteurs réelles des bâtiments (Open Buildings 2.5D)")
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import heights
        heights.run(a.zone, a.force)
    except Exception as ex:
        print(f"  hauteurs indisponibles ({ex}) : on garde les estimations")
    mapillary(bbox, out, a.mapillary or secrets().get("mapillary_token"), a.force)
    osm_lieux(bbox, out, a.force)
    rues_cachees(bbox, out, a.mapillary or secrets().get("mapillary_token"), a.force)
    print("\nCollecte terminée. Étape suivante : python pipeline/build.py --zone " + a.zone)


if __name__ == "__main__":
    main()
