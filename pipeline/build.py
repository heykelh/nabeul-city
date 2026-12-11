#!/usr/bin/env python3
"""
Nabeul City — étape 2 : CONSTRUCTION du monde 3D en tuiles de 500 m.

Lit data/raw/<zone>/ (Overture + relief) et produit dans web/world/<zone>/ :
  tiles/t_<i>_<j>.glb    géométrie 3D de chaque tuile (glTF binaire, mètres, Y vers le haut)
  tiles/t_<i>_<j>.json   collisions (emprises au sol) + relief local de la tuile
  world.json             index des tuiles, points de départ, lieux réels, emprise
  minimap.jpg            carte de toute la zone

    python pipeline/build.py --zone nabeul_city            (toutes les tuiles, tous les cœurs du PC)
    python pipeline/build.py --zone nabeul --only 2        (rayon de 2 tuiles autour du départ, pour tester vite)

Repère : origine = Municipalité de Nabeul ; x = est, y = nord, z = altitude (m).
Dans les .glb : X = est, Y = altitude, Z = -nord (convention glTF).
"""
import argparse, json, math, os, pickle, random, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import shapely
import trimesh
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box, shape
from shapely.ops import nearest_points, unary_union
import shapely.ops

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "config", "world.json"), encoding="utf-8"))
ORIGIN = CFG["origine_lon_lat"]
K = math.cos(math.radians(ORIGIN[1]))
S = float(CFG["taille_tuile_m"])
GRID = 10.0  # pas du relief (m)


def xy(lon, lat):
    return ((np.asarray(lon) - ORIGIN[0]) * 111320 * K, (np.asarray(lat) - ORIGIN[1]) * 110574)


# lieux repérés dans les données Overture et la vidéo de l'utilisateur (repère local, mètres)
MEDINA = tuple(float(v) for v in xy(10.73637, 36.45647))     # Grande Mosquée / souk el Balgha
MEDINA_R = 240.0
NEAPOLIS = tuple(float(v) for v in xy(10.71781, 36.44152))   # site archéologique de Néapolis
NEAPOLIS_R = 75.0
CENTRE_MODERNE = tuple(float(v) for v in xy(10.73190, 36.45484))


def to_local(g):
    g = shapely.transform(g, lambda c: np.column_stack(xy(c[:, 0], c[:, 1])))
    return shapely.set_precision(g, 0.01)  # grille de 1 cm : évite les erreurs de calcul sur des bords presque confondus


PREC = [0.0]


def P(g):
    """en cas de nouvel essai après une erreur géométrique, on arrondit les résultats intermédiaires à 5 cm"""
    return shapely.set_precision(g, PREC[0]).buffer(0) if PREC[0] and not g.is_empty else g


# ============================================================ styles
ROAD_W = {"motorway": 16, "trunk": 15, "primary": 12, "secondary": 10, "tertiary": 8, "unclassified": 6, "residential": 5,
          "living_street": 4, "service": 3.5, "pedestrian": 4, "track": 3, "footway": 1.6, "path": 1.4, "steps": 1.6,
          "cycleway": 1.8, "bridleway": 1.5, "unknown": 4}
URBAN_ROADS = {"primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "trunk"}
COL = {
    "Sol": (214, 198, 166), "Routes": (122, 120, 116), "Pistes": (176, 150, 112), "Trottoirs": (196, 192, 184),
    "Lit_oued_sec": (188, 160, 118), "Eau": (60, 125, 160), "Piscines": (64, 170, 214), "Plage": (238, 214, 168),
    "Parcs": (138, 158, 98), "Terrains_sport": (96, 150, 80), "Cimetieres": (170, 168, 150), "Cultures": (168, 170, 104),
    "Vergers": (150, 160, 96), "Foret": (92, 126, 74), "Garrigue": (160, 156, 104), "Prairie": (196, 184, 146),
    "Sol_nu": (222, 204, 168), "Voie_ferree": (110, 96, 84), "Murs": (244, 241, 234), "Clotures": (150, 150, 140),
    "Portes_fenetres_bleues": (31, 94, 168), "Toits": (212, 204, 190),
    "Corniche": (204, 156, 142), "Ruines": (186, 172, 126), "Paves_medina": (160, 154, 144),
}
COVER = {"forest": "Foret", "shrub": "Garrigue", "grass": "Prairie", "crop": "Cultures", "barren": "Sol_nu",
         "wetland": "Prairie", "moss": "Prairie"}
LANDUSE = {"park": "Parcs", "garden": "Parcs", "grass": "Prairie", "village_green": "Parcs", "recreation_ground": "Parcs",
           "pitch": "Terrains_sport", "stadium": "Terrains_sport", "track": "Terrains_sport", "cemetery": "Cimetieres",
           "grave_yard": "Cimetieres", "farmland": "Cultures", "orchard": "Vergers", "vineyard": "Vergers",
           "plant_nursery": "Vergers", "meadow": "Prairie", "beach_resort": "Plage"}
# Palette des façades relevée sur des photos de rue de Nabeul : chaux blanche dominante, crème, gris clair,
# un peu de pastel et quelques maisons en brique non enduites (chantiers).
# couleurs des murs observées dans les rues de Nabeul : surtout blanc, puis crème, sable, ocre et béton brut
WALLS = ([(248, 247, 243)] * 9 + [(240, 236, 226)] * 3 + [(236, 224, 196)] * 3 + [(222, 200, 160)] * 3 +
         [(206, 178, 132), (198, 194, 184)])
CAT_FR = {"cafe": "Café", "coffee_shop": "Café", "restaurant": "Restaurant", "fast_food_restaurant": "Snack",
          "pizza_restaurant": "Pizzeria", "bakery": "Boulangerie", "pastry_shop": "Pâtisserie", "bank": "Banque",
          "atm": "Distributeur", "pharmacy": "Pharmacie", "mosque": "Mosquée", "hotel": "Hôtel", "resort": "Hôtel-club",
          "school": "École", "college_university": "Université", "hospital": "Hôpital", "doctor": "Médecin",
          "dentist": "Dentiste", "supermarket": "Supermarché", "grocery_store": "Épicerie", "convenience_store": "Supérette",
          "clothing_store": "Vêtements", "beauty_salon": "Salon de beauté", "hair_salon": "Coiffeur", "barber": "Barbier",
          "car_dealer": "Concession auto", "automotive_repair": "Garage", "gas_station": "Station-service", "park": "Parc",
          "beach": "Plage", "museum": "Musée", "police_department": "Police", "post_office": "Poste",
          "town_hall": "Mairie", "gym": "Salle de sport", "pottery": "Poterie", "ceramics": "Céramique",
          "real_estate_agent": "Agence immobilière", "lawyer": "Avocat", "furniture_store": "Meubles",
          "mobile_phone_store": "Téléphonie", "bus_station": "Gare routière", "train_station": "Gare",
          "night_club": "Boîte de nuit", "bar": "Bar", "ice_cream_shop": "Glacier", "souvenir_shop": "Souvenirs",
          "marina": "Marina", "amusement_park": "Parc d'attractions", "spa": "Spa", "library": "Bibliothèque",
          "book_store": "Librairie", "butcher_shop": "Boucherie", "landmark_and_historical_building": "Monument"}


# ============================================================ chargement (processus principal)
def load_world(raw, zone_bbox):
    import rasterio
    from scipy.ndimage import gaussian_filter

    def feats(t):
        f = os.path.join(raw, f"overture_{t}.geojson")
        return json.load(open(f, encoding="utf-8"))["features"] if os.path.exists(f) else []

    x0, y0 = xy(zone_bbox[0], zone_bbox[1])
    x1, y1 = xy(zone_bbox[2], zone_bbox[3])
    W = {"extent": [float(x0), float(y0), float(x1), float(y1)]}
    QUARTIERS = []
    fq = os.path.join(ROOT, "config", "hauteurs.json")
    if os.path.exists(fq):
        for q in json.load(open(fq, encoding="utf-8")).get("quartiers", []):
            QUARTIERS.append({"pt": Point(*xy(*q["centre"])), "r": q["rayon_m"],
                              "fl": [int(k) for k in q["etages"]], "w": list(q["etages"].values())})
        print(f"  hauteurs par quartier : {len(QUARTIERS)} quartiers (config/hauteurs.json)")

    # --- relief : modèle de SURFACE 30 m -> lissage fort pour ne garder que la pente du sol
    # FABDEM (terrain nu) si présent : bien moins de lissage nécessaire ; sinon Copernicus (surface, avec toits et arbres)
    fab = os.path.join(raw, "relief_fabdem_30m.tif")
    with rasterio.open(fab if os.path.exists(fab) else os.path.join(raw, "relief_copernicus_30m.tif")) as src:
        dem = src.read(1).astype(float)
        T = src.transform
    print(f"  relief : {'FABDEM terrain nu' if os.path.exists(fab) else 'Copernicus surface (lissé)'}")
    dem = gaussian_filter(np.where(dem < -5, 0, dem), sigma=0.9 if os.path.exists(fab) else 2.2)
    gx = np.arange(math.floor(x0 / GRID) * GRID - GRID, x1 + 2 * GRID, GRID)
    gy = np.arange(math.floor(y0 / GRID) * GRID - GRID, y1 + 2 * GRID, GRID)
    GX, GY = np.meshgrid(gx, gy)
    lon = ORIGIN[0] + GX / (111320 * K)
    lat = ORIGIN[1] + GY / 110574
    col = (lon - T.c) / T.a - 0.5
    row = (lat - T.f) / T.e - 0.5
    c0 = np.clip(np.floor(col).astype(int), 0, dem.shape[1] - 2)
    r0 = np.clip(np.floor(row).astype(int), 0, dem.shape[0] - 2)
    fc, fr = np.clip(col - c0, 0, 1), np.clip(row - r0, 0, 1)
    W["relief"] = {"x0": float(gx[0]), "y0": float(gy[0]), "H": (dem[r0, c0] * (1 - fc) * (1 - fr) + dem[r0, c0 + 1] * fc * (1 - fr) +
                                                                dem[r0 + 1, c0] * (1 - fc) * fr + dem[r0 + 1, c0 + 1] * fc * fr).astype(np.float32)}

    # --- mer
    ocean = []
    for f in feats("water"):
        p = f["properties"]
        if p.get("subtype") == "ocean" or p.get("class") in ("ocean", "sea"):
            if f["geometry"]["type"] in ("Polygon", "MultiPolygon"):
                ocean.append(to_local(shape(f["geometry"])).buffer(0))
    for f in feats("land"):  # si la couche "land" existe, la côte est encore plus précise
        pass
    W["ocean"] = unary_union(ocean) if ocean else Polygon()

    # --- eau : rivières, retenues, piscines ; oueds secs (intermittents)
    W["water_polys"], W["pools"], W["water_lines"], W["dry_lines"] = [], [], [], []
    for f in feats("water"):
        p, g = f["properties"], f["geometry"]
        if p.get("subtype") in ("ocean", "physical") or p.get("class") in ("ocean", "sea", "bay", "strait", "cape"):
            continue
        nm = json.dumps(p.get("names") or {}, ensure_ascii=False)
        G = to_local(shape(g))
        if g["type"] in ("Polygon", "MultiPolygon"):
            (W["pools"] if p.get("class") == "swimming_pool" else W["water_polys"]).append(G.buffer(0))
        elif g["type"] in ("LineString", "MultiLineString"):
            souhil = "Souhil" in nm or "سوحيل" in nm
            width = 34 if souhil else {"river": 18, "stream": 6, "canal": 6, "drain": 3, "ditch": 2}.get(p.get("class"), 4)
            (W["dry_lines"] if p.get("is_intermittent") or souhil else W["water_lines"]).append((G, width))

    # --- plages (couche land si présente)
    W["beach"] = [to_local(shape(f["geometry"])).buffer(0) for f in feats("land")
                  if f["properties"].get("class") in ("beach", "sand") and f["geometry"]["type"] in ("Polygon", "MultiPolygon")]

    # --- rues et rail
    W["roads"], W["rails"] = [], []
    for f in feats("segment"):
        p, g = f["properties"], f["geometry"]
        if g["type"] != "LineString":
            continue
        G = to_local(shape(g))
        if p.get("subtype") == "road":
            cls = p.get("class") or "unknown"
            surf = p.get("road_surface")
            unpaved = cls == "track" or (isinstance(surf, list) and any((r or {}).get("value") in ("unpaved", "gravel", "dirt") for r in surf))
            nm = (p.get("names") or {}).get("primary") if p.get("names") else None
            W["roads"].append((G, cls, nm, bool(unpaved)))
        elif p.get("subtype") == "rail":
            W["rails"].append(G)

    # --- occupation du sol
    W["landuse"] = [(to_local(shape(f["geometry"])).buffer(0), LANDUSE[f["properties"].get("class")])
                    for f in feats("land_use") if f["properties"].get("class") in LANDUSE
                    and f["geometry"]["type"] in ("Polygon", "MultiPolygon")]
    W["landcover"] = [(to_local(shape(f["geometry"])).buffer(0), COVER[f["properties"].get("subtype")])
                      for f in feats("land_cover") if f["properties"].get("subtype") in COVER
                      and f["geometry"]["type"] in ("Polygon", "MultiPolygon")]

    # --- murs et clôtures réels
    W["walls"] = []
    for f in feats("infrastructure"):
        p, g = f["properties"], f["geometry"]
        if p.get("class") in ("wall", "fence", "city_wall", "retaining_wall") and g["type"] in ("LineString", "MultiLineString"):
            W["walls"].append((to_local(shape(g)), "fence" if p.get("class") == "fence" else "wall"))

    # --- bâtiments réels
    rnd = random.Random(8000)
    W["buildings"] = []
    for f in feats("building"):
        p = f["properties"]
        if p.get("is_underground"):
            continue
        G = to_local(shape(f["geometry"])).buffer(0)
        for poly in getattr(G, "geoms", [G]):
            if poly.geom_type != "Polygon" or poly.area < 12:
                continue
            poly = poly.simplify(0.3)
            if poly.geom_type != "Polygon" or not poly.is_valid or poly.is_empty:
                continue
            cls = p.get("class") or p.get("subtype")
            h, fl, known = p.get("height"), p.get("num_floors"), True
            if h is None and fl:
                h = fl * 3.2
            if h is None:
                known = False
                A = poly.area
                qz = next((q for q in QUARTIERS if poly.centroid.distance(q["pt"]) < q["r"]), None)
                if cls in ("hotel", "apartments"):
                    fl = rnd.choice([4, 5, 6])
                elif qz and A >= 40 and cls not in ("mosque", "religious"):
                    fl = rnd.choices(qz["fl"], qz["w"])[0]
                elif cls in ("mosque", "religious"):
                    fl = 2
                elif A < 40:
                    fl = 1
                elif A < 120:
                    fl = rnd.choices([1, 2, 3], [3, 6, 1])[0]
                elif A < 400:
                    fl = rnd.choices([2, 3, 4], [5, 4, 1])[0]
                else:
                    fl = rnd.choices([2, 3, 4, 5], [2, 4, 3, 1])[0]
                h = fl * 3.2
            src = ((p.get("sources") or [{}])[0] or {}).get("dataset", "?")
            W["buildings"].append({"poly": poly, "h": float(h), "known": known, "cls": cls, "src": src,
                                   "name": (p.get("names") or {}).get("primary") if p.get("names") else None})

    # --- hauteurs réelles mesurées : Open Buildings 2.5D (pipeline/heights.py), pour les bâtiments sans hauteur Overture
    fh = os.path.join(raw, "hauteurs_openbuildings.tif")
    if os.path.exists(fh):
        from rasterio.warp import transform as warp_tf
        with rasterio.open(fh) as src:
            hr = src.read(1).astype(np.float32) / 10.0
            inv, crs = ~src.transform, src.crs
        idx, px, py = [], [], []
        for i, b in enumerate(W["buildings"]):
            if b["known"]:
                continue
            poly = b["poly"].buffer(-1.5) if b["poly"].area > 60 else b["poly"]   # évite de lire la rue voisine
            if poly.is_empty:
                poly = b["poly"]
            x0b, y0b, x1b, y1b = poly.bounds
            st = max(2.0, math.sqrt(poly.area) / 6)
            gx, gy = np.meshgrid(np.arange(x0b + st / 2, x1b, st), np.arange(y0b + st / 2, y1b, st))
            pts = shapely.points(gx.ravel(), gy.ravel())
            ok = shapely.contains(poly, pts)
            cx, cy = gx.ravel()[ok], gy.ravel()[ok]
            if cx.size == 0:
                c = poly.representative_point(); cx, cy = np.array([c.x]), np.array([c.y])
            idx.append(np.full(cx.size, i)); px.append(cx); py.append(cy)
        if idx:
            idx, px, py = np.concatenate(idx), np.concatenate(px), np.concatenate(py)
            lon = ORIGIN[0] + px / (111320 * K); lat = ORIGIN[1] + py / 110574
            ux, uy = warp_tf("EPSG:4326", crs, lon.tolist(), lat.tolist())
            col, row = inv * (np.asarray(ux), np.asarray(uy))
            col, row = np.floor(col).astype(int), np.floor(row).astype(int)
            inside = (row >= 0) & (row < hr.shape[0]) & (col >= 0) & (col < hr.shape[1])
            val = np.zeros(idx.size, np.float32)
            val[inside] = hr[row[inside], col[inside]]
            n_ob = 0
            order = np.argsort(idx, kind="stable")
            idx, val = idx[order], val[order]
            cuts = np.flatnonzero(np.diff(idx)) + 1
            for grp_i, grp_v in zip(np.split(idx, cuts), np.split(val, cuts)):
                v = grp_v[grp_v > 1.0]
                if v.size < max(1, grp_v.size // 3):
                    continue                                         # le modèle n'y voit pas de bâtiment : on garde l'estimation
                hm = float(np.percentile(v, 70))
                if hm < 2.5:
                    continue
                fl = max(1, int(round(hm / STOREY)))
                b = W["buildings"][int(grp_i[0])]
                b["h"], b["h_src"] = fl * STOREY, "openbuildings"
                n_ob += 1
            print(f"  hauteurs mesurées Open Buildings 2.5D : {n_ob} bâtiments")

    # --- mobilier urbain réel détecté par Mapillary sur ses photos de rue
    W["street"] = []
    fm = os.path.join(raw, "mapillary_map_features.geojson")
    if os.path.exists(fm):
        for f in json.load(open(fm, encoding="utf-8"))["features"]:
            o = (f["properties"].get("objet") or "")
            if f["geometry"]["type"] == "Point" and o:
                x, y = xy(*f["geometry"]["coordinates"][:2])
                W["street"].append((float(x), float(y), o))
    print(f"  objets Mapillary : {len(W['street'])}")

    # --- doublons : Microsoft, Google et OSM détectent parfois le même bâtiment. On garde le plus grand, on retire
    # les copies (recouvrement > 30 %) et on découpe les petits chevauchements (sinon les murs se superposent et scintillent).
    W["buildings"].sort(key=lambda b: -b["poly"].area)
    tree = shapely.STRtree([b["poly"] for b in W["buildings"]])
    keep, dropped = [True] * len(W["buildings"]), 0
    for i, b in enumerate(W["buildings"]):
        p = b["poly"]
        for j in tree.query(p):
            if j >= i or not keep[j]:
                continue
            o = W["buildings"][j]["poly"]
            inter = p.intersection(o).area
            if inter <= 0.01:
                continue
            if inter > 0.3 * p.area:
                keep[i] = False
                dropped += 1
                break
            p = p.difference(o.buffer(0.05))
        if keep[i]:
            p = max(getattr(p, "geoms", [p]), key=lambda g: g.area) if not p.is_empty else p
            if p.is_empty or p.geom_type != "Polygon" or p.area < 12:
                keep[i] = False
            else:
                b["poly"] = p
    W["buildings"] = [b for b, k in zip(W["buildings"], keep) if k]
    print(f"  doublons de bâtiments retirés : {dropped}")

    # --- mosquées : Overture ne les classe pas toujours, mais leur nom les trahit (جامع, مسجد, Mosquée…)
    MOSQ = ("جامع", "مسجد", "mosqu", "masjid", "jamaa", "jemaa")
    mpts = []
    for f in feats("place"):
        g, p = f["geometry"], f["properties"]
        txt = json.dumps(p.get("names") or {}, ensure_ascii=False).lower() + " " + json.dumps([p.get("categories"), p.get("basic_category"), p.get("taxonomy")]).lower()
        lon_, lat_ = g["coordinates"][:2] if g["type"] == "Point" else (0, 0)
        rough = all(abs(v * 1e4 - round(v * 1e4)) < 1e-6 for v in (lon_, lat_))   # position arrondie (ex. 10.7333, 36.45) : point au hasard, ignoré
        grande = "الجامع الكبير" in txt
        if g["type"] == "Point" and not rough and (grande or (any(k in txt for k in MOSQ) and not any(k in txt for k in ("ترميم", "لجنة", "dentaire", "store")))):
            mpts.append((Point(*xy(*g["coordinates"][:2])), "الجامع الكبير" if grande else (p.get("names") or {}).get("primary")))
    btree = shapely.STRtree([b["poly"] for b in W["buildings"]])
    n_m = 0
    for pt, nm in mpts:
        near = btree.query(pt.buffer(60 if nm == "الجامع الكبير" else 30))
        if not len(near):
            continue
        k = min(near, key=lambda k: W["buildings"][k]["poly"].distance(pt) - 0.002 * W["buildings"][k]["poly"].area)
        b = W["buildings"][k]
        if nm == "الجامع الكبير":
            k = max(near, key=lambda k: W["buildings"][k]["poly"].area - 4 * W["buildings"][k]["poly"].distance(pt))
            b = W["buildings"][k]
        if b["poly"].distance(pt) < (60 if nm == "الجامع الكبير" else 30) and b["poly"].area > 60 and (b["cls"] != "mosque" or not b.get("name") or nm == "الجامع الكبير"):
            b["cls"], b["name"] = "mosque", nm or b["name"]   # mosquée déjà connue d'Overture mais sans nom : on lui donne le sien
            n_m += 1
    for b in W["buildings"]:
        if b["cls"] == "mosque" and b["h"] > 9:
            b["h"] = 7.5  # salle de prière : un grand volume bas
    print(f"  mosquées repérées : {sum(1 for b in W['buildings'] if b['cls'] == 'mosque')} (dont {n_m} par leur nom)")

    # --- OpenStreetMap (collect.py, étape 4) : mosquées et minarets exacts, monuments, fontaines, sites historiques
    W["landmarks"], W["ruines_osm"] = [], []
    fo = os.path.join(raw, "osm_lieux.json")
    if os.path.exists(fo):
        els = json.load(open(fo, encoding="utf-8")).get("elements", [])

        def geom_of(el):
            if el["type"] == "node":
                return Point(*xy(el["lon"], el["lat"]))
            if el["type"] == "way" and el.get("geometry"):
                pts = [xy(q["lon"], q["lat"]) for q in el["geometry"]]
                if len(pts) >= 4 and pts[0] == pts[-1]:
                    return P(Polygon(pts))
                return LineString(pts) if len(pts) > 1 else None
            if el["type"] == "relation":
                polys = []
                for m in el.get("members", []):
                    if m.get("role") == "outer" and m.get("geometry"):
                        pts = [xy(q["lon"], q["lat"]) for q in m["geometry"]]
                        if len(pts) >= 4:
                            polys.append(Polygon(pts))
                return P(unary_union(polys)) if polys else None
            return None

        def num(v):
            try:
                return float(str(v).replace("m", "").replace(",", ".").split(";")[0].strip())
            except Exception:
                return None

        W["power"] = []
        for el in els:
            t = el.get("tags") or {}
            if t.get("power") in ("line",) and el["type"] == "way" and el.get("geometry"):
                pts = [xy(q["lon"], q["lat"]) for q in el["geometry"]]
                if len(pts) > 1:
                    W["power"].append(LineString(pts))
        bt = shapely.STRtree([b["poly"] for b in W["buildings"]])
        n_new = n_osm = n_min = 0
        minarets = []
        for el in els:
            t = el.get("tags") or {}
            g = geom_of(el)
            if g is None or g.is_empty:
                continue
            nm = t.get("name:fr") or t.get("name") or t.get("name:ar")
            if t.get("man_made") == "minaret" or t.get("tower:type") == "minaret":
                c_ = g.centroid
                minarets.append((c_.x, c_.y, num(t.get("height"))))
                n_min += 1
                continue
            if t.get("religion") == "muslim" or t.get("building") == "mosque":
                hh = num(t.get("height")) or ((num(t.get("building:levels")) or 0) * 3.4) or None
                if g.geom_type in ("Polygon", "MultiPolygon") and g.area > 25:
                    cand = [k for k in bt.query(g) if W["buildings"][k]["poly"].intersection(g).area > 0.3 * W["buildings"][k]["poly"].area]
                    if cand:
                        k = max(cand, key=lambda k: W["buildings"][k]["poly"].area)
                        b = W["buildings"][k]
                    else:                       # mosquée dessinée dans OSM mais absente des bâtiments Overture : on l'ajoute
                        b = {"poly": g if g.geom_type == "Polygon" else max(g.geoms, key=lambda q: q.area), "h": hh or 7.5,
                             "known": bool(hh), "cls": "mosque", "name": nm, "src": "osm"}
                        W["buildings"].append(b); n_new += 1
                else:
                    near = [k for k in bt.query(g.buffer(25)) if W["buildings"][k]["poly"].area > 40]
                    if not near:
                        continue
                    k = min(near, key=lambda k: W["buildings"][k]["poly"].distance(g) - 0.002 * W["buildings"][k]["poly"].area)
                    b = W["buildings"][k]
                b["cls"] = "mosque"; b["osm"] = True
                if nm and not any(k in (b.get("name") or "") for k in ("جامع", "مسجد", "عاشور")):
                    b["name"] = nm                 # le nom OSM de la mosquée prime (sauf nom de mosquée déjà connu)
                if hh:
                    b["h"] = max(4.0, min(hh, 14.0)); b["known"] = True
                n_osm += 1
                continue
            # lieux remarquables : modèles génériques à leur position exacte
            kind = None
            if nm and any(k in nm for k in ("الجرة", "La Jarre", "Jarre")):
                kind = None                     # la jarre géante a son propre modèle (config/monuments.json)
            elif nm and any(k in nm for k in ("قوس", "Arc ")):
                kind = "arc"
            elif t.get("amenity") == "fountain":
                kind = "fontaine"
            elif t.get("historic") in ("monument", "memorial") or t.get("memorial") or t.get("tourism") == "artwork":
                kind = "monument"
            elif t.get("amenity") == "clock" or t.get("man_made") in ("tower", "water_tower", "lighthouse"):
                kind = "tour"
            elif t.get("historic") in ("archaeological_site", "ruins") and g.geom_type in ("Polygon", "MultiPolygon") and g.area > 150:
                W["ruines_osm"].append(g)
                kind = None
            if kind:
                c_ = g.centroid if g.geom_type != "Point" else g
                W["landmarks"].append({"kind": kind, "x": float(c_.x), "y": float(c_.y), "nom": nm,
                                       "h": num(t.get("height")), "sous": t.get("man_made") or t.get("historic") or ""})
            if nm:
                tf = {"fontaine": "Fontaine", "monument": "Monument", "tour": "Tour", "arc": "Monument"}.get(kind) or \
                     ("Site historique" if t.get("historic") else "Musée" if t.get("tourism") == "museum" else "Lieu")
                W.setdefault("osm_places", []).append({"nom": nm, "categorie": "osm", "type_fr": tf, "x": round(float(g.centroid.x), 1), "y": round(float(g.centroid.y), 1)})
        # une mosquée devinée d'après Overture à moins de 90 m d'une mosquée exacte d'OSM est un doublon : on l'annule
        osm_m = [b["poly"].centroid for b in W["buildings"] if b["cls"] == "mosque" and b.get("osm")]
        if osm_m:
            for b in W["buildings"]:
                if b["cls"] == "mosque" and not b.get("osm") and min(c_.distance(b["poly"].centroid) for c_ in osm_m) < 90:
                    b["cls"], b["name"] = "yes", None
        # chaque minaret cartographié va à la mosquée la plus proche (30 m)
        mos_idx = [k for k, b in enumerate(W["buildings"]) if b["cls"] == "mosque"]
        for mx_, my_, mh in minarets:
            pt = Point(mx_, my_)
            k = min(mos_idx, key=lambda k: W["buildings"][k]["poly"].distance(pt), default=None)
            if k is not None and W["buildings"][k]["poly"].distance(pt) < 30:
                W["buildings"][k]["minaret"] = (mx_, my_)
                if mh:
                    W["buildings"][k]["minaret_h"] = mh
        for k in mos_idx:                       # style stable par mosquée
            r_ = random.Random(k * 977)
            W["buildings"][k]["mstyle"] = r_.choices((0, 1, 2), (4, 3, 3) if W["buildings"][k]["poly"].area > 250 else (2, 1, 5))[0]
            W["buildings"][k]["mgreen"] = r_.random() < 0.35
        print(f"  OpenStreetMap : {n_osm} mosquées (dont {n_new} ajoutées), {n_min} minarets exacts, "
              f"{len(W['landmarks'])} monuments/fontaines/tours, {len(W['ruines_osm'])} sites archéologiques, {len(W['power'])} lignes électriques")
        # liste des mosquées pour l'utilisateur (afin d'envoyer des photos de celles à modéliser sur mesure)
        W["liste_mosquees"] = []
        for k in mos_idx:
            b = W["buildings"][k]; c_ = b["poly"].centroid
            lon = ORIGIN[0] + c_.x / (111320 * K); lat = ORIGIN[1] + c_.y / 110574
            W["liste_mosquees"].append({"nom": b.get("name") or "(sans nom)", "lat": round(lat, 6), "lon": round(lon, 6),
                                        "minaret_exact": bool(b.get("minaret")), "source": "OSM" if b.get("osm") else "Overture"})

    # --- façades : style par bâtiment + rez-de-chaussée commerçant là où Overture recense un commerce
    NON_SHOP = ("mosque", "school", "park", "beach", "hospital", "police", "town_hall", "place_of_worship", "landmark",
                "college", "university", "kindergarten", "cemetery", "bus_station", "train_station", "playground", "monument")
    shop_pts = []
    for f in feats("place"):
        g, p = f["geometry"], f["properties"]
        cat = ((p.get("categories") or {}).get("primary") or p.get("basic_category")
               or ((p.get("taxonomy") or {}).get("primary") if isinstance(p.get("taxonomy"), dict) else "") or "")
        if g["type"] == "Point" and cat and not any(k in cat for k in NON_SHOP):
            shop_pts.append(Point(*xy(*g["coordinates"][:2])))
    btree = shapely.STRtree([b["poly"] for b in W["buildings"]])
    for b in W["buildings"]:
        b["shop"] = False
    for pt in shop_pts:
        near = btree.query(pt.buffer(10))
        if len(near):
            k = min(near, key=lambda k: W["buildings"][k]["poly"].distance(pt))
            if W["buildings"][k]["poly"].distance(pt) < 10:
                W["buildings"][k]["shop"] = True
    for i, b in enumerate(W["buildings"]):
        b["style"] = random.Random(i * 7919).randrange(8)
        if b["h"] >= 5 * 3.2 - 0.1 and b["poly"].centroid.distance(Point(*CENTRE_MODERNE)) < 900 \
                and b["poly"].centroid.distance(Point(*MEDINA)) > MEDINA_R + 120 and random.Random(i * 31).random() < 0.35:
            b["style"] = 8           # immeuble de bureaux à façade vitrée bleue (centre de Nabeul)
        c_ = b["poly"].centroid
        p_br = 0.18
        for (zx, zy), zr, zp in BRIQUE_ZONES:
            if math.hypot(c_.x - zx, c_.y - zy) < zr:
                p_br = zp
        rr_ = random.Random(i * 53).random()
        if b.get("style", 0) < 8 and b["h"] >= 2 * 3.2 - 0.1 and c_.distance(Point(*MEDINA)) > MEDINA_R and rr_ < p_br:
            # étages en briques rouges pas encore enduites, ossature béton apparente (très courant) : 1 à 2 niveaux
            nf_ = int(round(b["h"] / 3.2))
            b["brick"] = 1 if nf_ <= 2 or rr_ > p_br * 0.55 else min(nf_ - 1, 2)
    print(f"  bâtiments avec boutique au rez-de-chaussée : {sum(b['shop'] for b in W['buildings'])}")

    # --- rues absentes des cartes (collect.py étape 5) : routes vues par l'IA de Microsoft sur les images aériennes
    #     et traces des séquences de photos Mapillary ; on garde seulement ce qui est loin des rues déjà connues
    batiments_reels(W)
    W["rues_ajoutees"] = 0
    frc = os.path.join(raw, "rues_cachees.geojson")
    if os.path.exists(frc):
        t_rc = time.time()
        feats_rc = json.load(open(frc, encoding="utf-8")).get("features", [])
        print(f"  rues absentes des cartes : tri de {len(feats_rc)} tracés…", flush=True)
        # rues connues élargies de 9 m, calculées une seule fois (avant : union recalculée pour chaque tracé = blocage)
        known_b = shapely.buffer(np.array([r[0] for r in W["roads"]], dtype=object), 9.0, quad_segs=2)
        ktree = shapely.STRtree(known_b)
        btree_ = shapely.STRtree([b["poly"] for b in W["buildings"]]) if W["buildings"] else None
        cands = []
        for f in feats_rc:
            pr = f.get("properties") or {}
            if pr.get("source") == "mapillary" and not (0.3 < (pr.get("vitesse_ms") or 0) < 30):
                continue                                    # trace GPS aberrante
            try:
                g = to_local(shape(f["geometry"]))
            except Exception:
                continue
            for ln in getattr(g, "geoms", [g]):
                if ln.geom_type == "LineString" and ln.length >= 25:
                    cands.append((ln.simplify(2.5) if pr.get("source") == "mapillary" else ln, pr))
        cands.sort(key=lambda c: (c[1].get("source") != "microsoft", -c[0].length))   # Microsoft d'abord, longs d'abord
        grid = {}                                            # tracés déjà ajoutés, rangés par carrés de 100 m

        def cells(geom):
            x0_, y0_, x1_, y1_ = geom.bounds
            return [(i, j) for i in range(int(x0_ // 100), int(x1_ // 100) + 1) for j in range(int(y0_ // 100), int(y1_ // 100) + 1)]
        added = []
        for n_, (ln, pr) in enumerate(cands, 1):
            if n_ % 2000 == 0:
                print(f"    {n_}/{len(cands)} tracés examinés, {len(added)} gardés ({time.time() - t_rc:.0f} s)", flush=True)
            hits = ktree.query(ln, predicate="intersects")
            rest = ln.difference(unary_union(known_b[hits])) if len(hits) else ln
            if rest.is_empty:
                continue
            near_add = {id(o): o for c in cells(ln) for o in grid.get(c, ())}
            if near_add:
                rest = rest.difference(unary_union(list(near_add.values())))
            for part in getattr(rest, "geoms", [rest]):
                if part.geom_type != "LineString" or part.length < 25:
                    continue
                if btree_ is not None:                      # une vraie rue ne traverse pas les maisons
                    inter = sum(part.intersection(W["buildings"][i]["poly"]).length for i in btree_.query(part, predicate="intersects"))
                    if inter > 0.12 * part.length:
                        continue
                if pr.get("source") == "microsoft":
                    cls = "residential" if (pr.get("largeur") or 5) >= 4.5 else "service"
                else:
                    cls = "footway" if (pr.get("vitesse_ms") or 0) < 2.6 else "service"
                W["roads"].append((part, cls, None, False))
                added.append(part)
                pb = part.buffer(9.0, quad_segs=2)
                for c in cells(pb):
                    grid.setdefault(c, []).append(pb)
        W["rues_ajoutees"] = len(added)
        print(f"  rues absentes des cartes ajoutées : {len(added)} tronçons, {sum(a_.length for a_ in added) / 1000:.1f} km "
              f"({time.time() - t_rc:.0f} s)", flush=True)
    # --- ronds-points : îlots presque circulaires au milieu du réseau (palmiers au centre, comme en vrai)
    W["ronds_points"] = []
    try:
        net = unary_union([r[0] for r in W["roads"] if r[1] in URBAN_ROADS or r[1] in ("motorway", "service")])
        for face in shapely.ops.polygonize(net):
            a_, per = face.area, face.length
            if 25 < a_ < 5000 and 4 * math.pi * a_ / per ** 2 > 0.88:
                c_ = face.centroid
                W["ronds_points"].append((round(c_.x, 1), round(c_.y, 1), round(math.sqrt(a_ / math.pi), 1)))
    except Exception as ex:
        print(f"  ronds-points non détectés ({ex})")
    print(f"  ronds-points : {len(W['ronds_points'])}")

    # --- lieux
    W["places"] = []
    for f in feats("place"):
        g, p = f["geometry"], f["properties"]
        nm = (p.get("names") or {}).get("primary") if p.get("names") else None
        if g["type"] != "Point" or not nm:
            continue
        x, y = xy(*g["coordinates"][:2])
        cat = (p.get("categories") or {}).get("primary") or p.get("basic_category") or ""
        tf = "Mosquée" if any(k in nm.lower() for k in ("جامع", "مسجد", "mosqu")) else CAT_FR.get(cat, cat.replace("_", " ").capitalize() or "Lieu")
        W["places"].append({"nom": nm, "categorie": cat, "type_fr": tf,
                            "x": round(float(x), 1), "y": round(float(y), 1)})
    for op in W.get("osm_places", []):          # noms OpenStreetMap absents d'Overture
        if not any(abs(p_["x"] - op["x"]) < 30 and abs(p_["y"] - op["y"]) < 30 and p_["nom"] == op["nom"] for p_ in W["places"]):
            W["places"].append(op)
    # --- quartiers (affichés quand on y entre) : polygones Overture/OSM, sinon points nommés (le plus proche)
    W["quartiers"] = []

    def add_q(nom, niveau, g):
        if not nom or g is None or g.is_empty:
            return
        if g.geom_type in ("Polygon", "MultiPolygon"):
            g = g.simplify(4)
            for pg in getattr(g, "geoms", [g]):
                if pg.area > 2000:
                    W["quartiers"].append({"nom": nom, "niveau": niveau, "aire": round(pg.area),
                                           "poly": [[round(x_, 1), round(y_, 1)] for x_, y_ in pg.exterior.coords]})
        else:
            c_ = g.centroid
            W["quartiers"].append({"nom": nom, "niveau": niveau, "x": round(c_.x, 1), "y": round(c_.y, 1)})

    for f in feats("division_area"):
        p_ = f["properties"]
        if p_.get("subtype") not in ("neighborhood", "microhood", "macrohood", "locality", "localadmin"):
            continue
        nm_ = (p_.get("names") or {}).get("primary")
        try:
            add_q(nm_, p_.get("subtype"), P(to_local(shape(f["geometry"]))))
        except Exception:
            pass
    fo = os.path.join(raw, "osm_lieux.json")
    if os.path.exists(fo):
        for el in json.load(open(fo, encoding="utf-8")).get("elements", []):
            t_ = el.get("tags") or {}
            nm_ = t_.get("name:fr") or t_.get("name")
            if t_.get("place") and el["type"] == "node":
                add_q(nm_, t_["place"], Point(*xy(el["lon"], el["lat"])))
            elif (t_.get("place") or t_.get("boundary") == "administrative") and el.get("geometry") or el.get("members"):
                pts = [xy(q_["lon"], q_["lat"]) for q_ in el.get("geometry") or []]
                if el["type"] == "relation":
                    polys = [Polygon([xy(q_["lon"], q_["lat"]) for q_ in m_["geometry"]]) for m_ in el.get("members", [])
                             if m_.get("role") == "outer" and len(m_.get("geometry") or []) >= 4]
                    if polys and (t_.get("place") or t_.get("boundary") == "administrative"):
                        add_q(nm_, t_.get("place") or f"admin{t_.get('admin_level')}", P(unary_union(polys)))
                elif len(pts) >= 4 and pts[0] == pts[-1] and t_.get("place"):
                    add_q(nm_, t_["place"], P(Polygon(pts)))
    for q_ in json.load(open(os.path.join(ROOT, "config", "hauteurs.json"), encoding="utf-8")).get("quartiers", []):
        if not any(z_["nom"] == q_["nom"] for z_ in W["quartiers"]):
            x_, y_ = xy(*q_["centre"])
            W["quartiers"].append({"nom": q_["nom"], "niveau": "config", "x": round(float(x_), 1), "y": round(float(y_), 1)})
    print(f"  quartiers : {sum(1 for z_ in W['quartiers'] if 'poly' in z_)} contours, {sum(1 for z_ in W['quartiers'] if 'x' in z_)} points nommés")
    # --- adresses (numéros de rue) Overture, si la zone en a
    W["adresses"] = []
    for f in feats("address"):
        p_ = f["properties"]
        if f["geometry"]["type"] != "Point":
            continue
        rue = p_.get("street") or ""
        num = p_.get("number") or ""
        if rue:
            x_, y_ = xy(*f["geometry"]["coordinates"][:2])
            W["adresses"].append([f"{num} {rue}".strip(), round(float(x_), 1), round(float(y_), 1)])
    if W["adresses"]:
        print(f"  adresses : {len(W['adresses'])}")
    # --- monuments faits sur mesure (config/monuments.json)
    W["monuments"] = []
    fm = os.path.join(ROOT, "config", "monuments.json")
    if os.path.exists(fm):
        for key, m in json.load(open(fm, encoding="utf-8")).items():
            if isinstance(m, dict) and m.get("lon") is not None and m.get("lat") is not None:
                mx_, my_ = xy(m["lon"], m["lat"])
                W["monuments"].append((key, float(mx_), float(my_), m))
        print(f"  monuments sur mesure placés : {len(W['monuments'])}")
    return W


# ============================================================ fabrication d'une tuile (processus de travail)
G = {}


def init_worker(cache):
    W = pickle.load(open(cache, "rb"))
    G["W"] = W
    G["road_tree"] = shapely.STRtree([r[0] for r in W["roads"]])
    G["bld_tree"] = shapely.STRtree([b["poly"] for b in W["buildings"]])
    G["lu_tree"] = shapely.STRtree([g for g, _ in W["landuse"]]) if W["landuse"] else None
    G["lc_tree"] = shapely.STRtree([g for g, _ in W["landcover"]]) if W["landcover"] else None
    G["wp_tree"] = shapely.STRtree(W["water_polys"]) if W["water_polys"] else None
    G["pool_tree"] = shapely.STRtree(W["pools"]) if W["pools"] else None
    G["wl_tree"] = shapely.STRtree([g for g, _ in W["water_lines"]]) if W["water_lines"] else None
    G["dl_tree"] = shapely.STRtree([g for g, _ in W["dry_lines"]]) if W["dry_lines"] else None
    G["wall_tree"] = shapely.STRtree([g for g, _ in W["walls"]]) if W["walls"] else None
    G["rail_tree"] = shapely.STRtree(W["rails"]) if W["rails"] else None
    G["beach_tree"] = shapely.STRtree(W["beach"]) if W["beach"] else None
    G["main_road_idx"] = [i for i, r in enumerate(W["roads"]) if r[1] not in ("footway", "path", "steps", "cycleway", "bridleway")]
    G["main_road_tree"] = shapely.STRtree([W["roads"][i][0] for i in G["main_road_idx"]])


def H(x, y):
    R = G["W"]["relief"]
    Hg = R["H"]
    fx = np.clip((np.asarray(x, float) - R["x0"]) / GRID, 0, Hg.shape[1] - 1.001)
    fy = np.clip((np.asarray(y, float) - R["y0"]) / GRID, 0, Hg.shape[0] - 1.001)
    i, j = np.floor(fx).astype(int), np.floor(fy).astype(int)
    u, v = fx - i, fy - j
    return Hg[j, i] * (1 - u) * (1 - v) + Hg[j, i + 1] * u * (1 - v) + Hg[j + 1, i] * (1 - u) * v + Hg[j + 1, i + 1] * u * v


def q(tree, geom):
    return [] if tree is None else tree.query(geom).tolist()


def color(m, rgb):
    if m is not None and len(m.faces):
        m.visual.face_colors = np.tile(np.array([*rgb, 255], dtype=np.uint8), (len(m.faces), 1))
    return m


def nappe(geom, dz, sub=22.0):
    """polygones plats -> maillage subdivisé posé sur le relief (+dz)"""
    out = []
    for g in getattr(geom, "geoms", [geom]):
        if g.is_empty or g.geom_type != "Polygon" or g.area < 0.5:
            continue
        try:
            v, f = trimesh.creation.triangulate_polygon(g.simplify(0.2))
        except Exception:
            continue
        v3 = np.column_stack([v, np.zeros(len(v))])
        v3, f = trimesh.remesh.subdivide_to_size(v3, f, max_edge=sub, max_iter=8)
        m = trimesh.Trimesh(v3, f, process=False)
        if len(m.faces) and m.face_normals[:, 2].mean() < 0:
            m.invert()
        m.vertices[:, 2] = H(m.vertices[:, 0], m.vertices[:, 1]) + dz
        out.append(m)
    return trimesh.util.concatenate(out) if out else None


def prism(poly, z0, h, wall, parapet=True, floor0=None, facade=None):
    """volume de bâtiment. L'alpha des couleurs transmet au jeu la phase des étages (hauteur du rez-de-chaussée
    modulo 3,2 m), pour que les fenêtres dessinées par le shader tombent sur les bons étages. 255 = pas de fenêtres."""
    m = trimesh.creation.extrude_polygon(poly, h)
    m.apply_translation([0, 0, z0])
    a = 255 if floor0 is None else int(round((floor0 % 3.2) / 3.2 * 250))
    c = np.tile(np.array([*wall, a], dtype=np.uint8), (len(m.faces), 1))
    c[m.face_normals[:, 2] > 0.9] = [*COL["Toits"], a]
    m.visual.face_colors = c
    m.unmerge_vertices()  # un sommet par face : normales exactes et nettes pour les fenêtres du shader
    fc_ = facade_coords(m, poly, floor0, facade)
    m.vertex_attributes["_fa"] = fc_[:, :2].copy(); m.vertex_attributes["_fb"] = fc_[:, 2:].copy()   # -> TEXCOORD_1 / TEXCOORD_2
    parts = [m]
    if parapet and poly.area > 60:
        ring = poly.difference(poly.buffer(-0.35))
        for g in getattr(ring, "geoms", [ring]):
            try:
                p = trimesh.creation.extrude_polygon(g, 0.9)
                p.apply_translation([0, 0, z0 + h])
                p = color(p, wall)
                p.unmerge_vertices()
                p.vertex_attributes["_fa"] = np.full((len(p.vertices), 2), -1.0, np.float32)  # acrotère : mur nu
                p.vertex_attributes["_fb"] = np.full((len(p.vertices), 2), -1.0, np.float32)
                parts.append(p)
            except Exception:
                pass
    return trimesh.util.concatenate(parts)


BAY = 3.3     # largeur visée d'une travée de façade (m)
STOREY = 3.2  # hauteur d'un étage (m)


def facade_coords(m, poly, floor0, facade):
    """Pour chaque sommet : (travée, étage, nb d'étages, style + 10 x boutique). -1 = pas de façade (toit, bâtiment spécial).
    Chaque mur reçoit un nombre entier de travées, pour que les images de façade tombent juste d'un coin à l'autre."""
    att = np.full((len(m.vertices), 4), -1.0, np.float32)
    if facade is None or floor0 is None:
        return att
    fn = m.face_normals
    vert_f = np.where(np.abs(fn[:, 2]) < 0.5)[0]
    if not len(vert_f):
        return att
    edges = []
    for ring in [poly.exterior, *poly.interiors]:
        c = np.array(ring.coords)
        edges += [(c[k], c[k + 1]) for k in range(len(c) - 1) if np.linalg.norm(c[k + 1] - c[k]) > 0.05]
    A = np.array([e[0] for e in edges]); B = np.array([e[1] for e in edges])
    D = B - A; L = np.linalg.norm(D, axis=1); U = D / L[:, None]
    nb = np.maximum(1, np.round(L / BAY))
    cen = m.triangles_center[vert_f][:, :2]
    # segment le plus proche de chaque triangle de mur
    t = np.clip(np.einsum("ted,ed->te", cen[:, None, :] - A[None], U), 0, L[None])
    proj = A[None] + t[..., None] * U[None]
    e_idx = np.argmin(np.linalg.norm(cen[:, None, :] - proj, axis=2), axis=1)
    vids = m.faces[vert_f]                     # (n, 3)
    ei = np.repeat(e_idx, 3)
    pv = m.vertices[vids.ravel()]
    u = np.einsum("nd,nd->n", pv[:, :2] - A[ei], U[ei]) / L[ei] * nb[ei]
    v = (pv[:, 2] - floor0) / STOREY
    att[vids.ravel(), 0] = np.clip(u, 0, None)
    att[vids.ravel(), 1] = v
    att[vids.ravel(), 2] = facade["floors"]
    att[vids.ravel(), 3] = facade["style"] + (10 if facade["shop"] else 0) + 100 * int(facade.get("brick") or 0)
    return att


def vertical(poly, h, rgb, extra=0.3):
    """mur posé sur le relief (base sous le sol, hauteur constante au-dessus du point le plus haut)"""
    xs, ys = np.array(poly.exterior.coords).T
    hz = H(xs, ys)
    m = trimesh.creation.extrude_polygon(poly, float(hz.max() - hz.min()) + h + extra)
    m.apply_translation([0, 0, float(hz.min()) - extra])
    return color(m, rgb)


# objets répétés (arbres, voitures, lampadaires) : enregistrés comme instances dans le JSON de la tuile ;
# le jeu affiche un modèle détaillé unique, répété des milliers de fois (web/assets/props, tools/make_props.py)
PROPS = {}


def prop(kind, x, y, z, rot, extra):
    PROPS.setdefault(kind, []).append([round(x, 2), round(y, 2), round(z, 2), round(rot, 2), extra])


# ---------------------------------------------------------------- balcons et ferronnerie sur les murs côté rue
# couleurs de fer (indice partagé avec web/js/props.js) : noir, vert sombre, blanc, bleu, brun, gris
FER_POIDS = [35, 15, 20, 12, 10, 8]
HAMMAMET_X = -6000
# quartiers où beaucoup de maisons ont leurs étages en briques non enduites (photos de Bir Chellouf / Jasmins)
BRIQUE_ZONES = [((-950.0, 950.0), 750.0, 0.5)]


def facade_fer(p, floor0, floors, shop, rnd, road_near):
    """Différencie les immeubles : grilles en fer forgé aux fenêtres, balcons (fer forgé ou balustres blancs),
    balcons filants sur les immeubles du centre. Un choix par bâtiment, appliqué aux murs qui donnent sur une rue."""
    c_ = p.centroid
    in_med = Point(*MEDINA).distance(c_) < MEDINA_R
    hamm = c_.x < HAMMAMET_X
    r = rnd.random()
    if in_med:
        mode = "grille_simple" if r < 0.5 else None
    elif floors <= 1:
        mode = "grille_fer" if r < 0.45 else "grille_simple" if r < 0.7 else None
    else:
        mode = "balcons" if r < 0.34 else "filant" if r < 0.5 else "grilles" if r < 0.85 else None
    if mode is None:
        return
    w = [x * (2.5 if (hamm and k == 2) else 1) for k, x in enumerate(FER_POIDS)]
    fc = rnd.choices(range(6), weights=w)[0]
    balc = "balcon_blanc" if (hamm and rnd.random() < 0.6) or (fc == 2 and rnd.random() < 0.3) else "balcon_fer"
    grille_k = "grille_fer" if rnd.random() < 0.6 else "grille_simple"
    alt = rnd.random() < 0.5                                    # une travée sur deux
    pr = shapely.geometry.polygon.orient(p, 1.0)
    c = np.array(pr.exterior.coords)
    n_obj = 0
    for k in range(len(c) - 1):
        a, b_ = c[k], c[k + 1]
        L = float(np.hypot(*(b_ - a)))
        if L < 2.6:
            continue
        U = (b_ - a) / L
        nrm = np.array([U[1], -U[0]])                           # extérieur (polygone dans le sens direct)
        mid = (a + b_) / 2
        if not road_near.contains(Point(*(mid + nrm * 4.0))):
            continue
        nb = max(1, int(round(L / BAY)))
        rot_ = math.atan2(nrm[1], nrm[0]) - math.pi / 2
        for j in range(nb):
            q_ = a + U * (j + 0.5) * L / nb
            for f in range(floors):
                z0 = floor0 + f * STOREY
                if f == 0:
                    if shop or mode == "filant":
                        continue
                    if mode in ("balcons", "grilles", "grille_fer", "grille_simple") and (j + f) % 3 != 1:
                        kind = mode if mode.startswith("grille") else grille_k
                        prop(kind, q_[0] + nrm[0] * 0.02, q_[1] + nrm[1] * 0.02, z0 + 0.9, rot_, fc); n_obj += 1
                    continue
                if mode == "filant" or (mode == "balcons" and (not alt or j % 2 == 0)):
                    if mode == "balcons" and nb > 1 and j % 2 == 1 and alt:
                        continue
                    prop(balc, q_[0], q_[1], z0 + 0.02, rot_, fc); n_obj += 1
                elif mode in ("grilles", "balcons") and rnd.random() < (0.85 if mode == "grilles" else 0.4):
                    prop(grille_k, q_[0] + nrm[0] * 0.02, q_[1] + nrm[1] * 0.02, z0 + 0.92, rot_, fc); n_obj += 1
                if n_obj > 60:
                    return


# ---------------------------------------------------------------- bâtiments refaits d'après une vraie photo
FER_NOMS = {"noir": 0, "vert": 1, "blanc": 2, "bleu": 3, "brun": 4, "gris": 5}


def hexrgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def batiments_reels(W):
    """config/batiments_reels.json : chaque entrée (point GPS) remplace le bâtiment qui contient ce point.
    Si l'emprise d'Overture regroupe plusieurs maisons, on découpe un carré de « taille_m » autour du point."""
    f = os.path.join(ROOT, "config", "batiments_reels.json")
    if not os.path.exists(f):
        return
    try:
        cfg = json.load(open(f, encoding="utf-8"))
    except Exception as ex:
        print(f"  batiments_reels.json illisible : {ex}"); return
    tree = shapely.STRtree([b["poly"] for b in W["buildings"]])
    for e in cfg.get("annuler_mosquees", []):            # mosquée mal placée dans les données : redevient une maison
        pt = to_local(Point(e["lon"], e["lat"]))
        for i in tree.query(pt.buffer(40)):
            b = W["buildings"][i]
            if b["cls"] in ("mosque", "religious") and b["poly"].distance(pt) < 40:
                b["cls"] = None; b["name"] = None; b["h"] = max(b["h"], 2 * STOREY)
                print("  mosquée mal placée retirée")
    n = 0
    for e in cfg.get("batiments", []):
        pt = to_local(Point(e["lon"], e["lat"]))
        idx = [i for i in tree.query(pt.buffer(25)) if W["buildings"][i]["poly"].distance(pt) < 25]
        if not idx:
            print(f"  bâtiment réel introuvable : {e.get('nom')}"); continue
        i = min(idx, key=lambda i: W["buildings"][i]["poly"].distance(pt))
        b = W["buildings"][i]
        t = float(e.get("taille_m", 0) or 0)
        if t and b["poly"].area > 1.8 * t * t:
            sq = shapely.geometry.box(pt.x - t / 2, pt.y - t / 2, pt.x + t / 2, pt.y + t / 2)
            piece, rest = b["poly"].intersection(sq), b["poly"].difference(sq)
            piece = max(getattr(piece, "geoms", [piece]), key=lambda g: g.area)
            if piece.geom_type == "Polygon" and piece.area > 20:
                for g in getattr(rest, "geoms", [rest]):
                    if g.geom_type == "Polygon" and g.area > 8:
                        W["buildings"].append({**b, "poly": g})
                b = {**b, "poly": piece}
                W["buildings"][i] = b
        b["reel"] = e
        b["h"] = e.get("etages", 2) * STOREY
        if e.get("type") == "mosquee":
            b["cls"] = "mosque"; b["name"] = e.get("nom")
        b["known"] = True; b["style"] = e.get("style_fenetres", b.get("style", 0)); b["shop"] = False
        n += 1
    print(f"  bâtiments refaits d'après photo : {n}")


def batiment_reel(p, base, b, rnd, road_near, out, extra):
    """construit un bâtiment décrit dans batiments_reels.json : volumes (avec façades) dans out, détails dans extra"""
    R = b["reel"]
    if R.get("type") == "mosquee":
        return mosquee_reelle(p, base, R, road_near, out, extra)
    if R.get("modele") == "detaillee":
        return maison_detaillee(p, base, R, road_near, out, extra)
    n = int(R.get("etages", 2))
    murs = [hexrgb(c) for c in R.get("murs", ["#f4f2ec"])]
    floor0 = base + 0.4
    fac = {"floors": n, "style": R.get("style_fenetres", 0), "shop": False, "brick": False}
    for k in range(n):
        z0 = base if k == 0 else floor0 + k * STOREY
        top = floor0 + (k + 1) * STOREY
        out.append(prism(p, z0, top - z0, murs[min(k, len(murs) - 1)], parapet=(k == n - 1), floor0=floor0, facade=fac))
    fc = FER_NOMS.get(R.get("fer", "noir"), 0)
    corn = hexrgb(R.get("corniche", "#f4f1ea"))
    pr = shapely.geometry.polygon.orient(p, 1.0)
    c = np.array(pr.exterior.coords)
    edges = []
    for k in range(len(c) - 1):
        a, b_ = c[k], c[k + 1]
        L = float(np.hypot(*(b_ - a)))
        if L < 1.5:
            continue
        U = (b_ - a) / L; nrm = np.array([U[1], -U[0]])
        edges.append((a, b_, L, U, nrm, road_near.contains(Point(*((a + b_) / 2 + nrm * 4.0)))))
    rue = [e for e in edges if e[5]] or sorted(edges, key=lambda e: -e[2])[:2]

    def strip(d):
        band = unary_union([LineString([a, b_]).buffer(d + 0.05, cap_style=3) for a, b_, *_ in rue])
        return p.buffer(d, join_style=2).difference(p).intersection(band)

    def slab(d, z, th, rgb):
        g = strip(d)
        for g_ in getattr(g, "geoms", [g]):
            if g_.geom_type == "Polygon" and g_.area > 0.3:
                m = trimesh.creation.extrude_polygon(g_, th); m.apply_translation([0, 0, z - th]); extra.append(color(m, rgb))
    bal = R.get("balcon_angle")
    if bal:
        d, e_ = float(bal.get("profondeur", 1.1)), int(bal.get("etage", 1))
        zb = floor0 + e_ * STOREY
        slab(d, zb, 0.22, corn)
        if bal.get("garde_corps", True):
            for a, b_, L, U, nrm, _ in rue:
                a2, b2 = a + nrm * (d - 0.04) - U * d, b_ + nrm * (d - 0.04) + U * d   # le long du bord, coins compris
                L2 = float(np.hypot(*(b2 - a2))); nb = max(1, int(round(L2 / 3.0)))
                rot_ = math.atan2(nrm[1], nrm[0]) - math.pi / 2
                for j in range(nb):
                    q_ = a2 + U * (j + 0.5) * L2 / nb
                    prop("garde_corps", q_[0], q_[1], zb, rot_, fc)
        if bal.get("colonnes", True):                         # colonnes aux angles saillants, du sol à l'auvent
            for i in range(len(rue) - 1):
                a1, b1, _, U1, n1, _ = rue[i]; a2, _, _, U2, n2, _ = rue[i + 1]
                if np.allclose(b1, a2) and (U1[0] * U2[1] - U1[1] * U2[0]) < 0:   # angle sortant entre deux murs sur rue
                    q_ = b1 + (n1 + n2) * (d - 0.2)
                    top_c = floor0 + (e_ + 1) * STOREY
                    col_ = trimesh.creation.box(extents=(0.32, 0.32, top_c - base)); col_.apply_translation([q_[0], q_[1], (top_c + base) / 2])
                    extra.append(color(col_, corn))
    auv = R.get("auvent_etage")
    if auv:
        slab(float(auv.get("profondeur", 1.2)), floor0 + int(auv.get("etage", 2)) * STOREY, 0.28, corn)
    if R.get("faience_rdc"):                                  # carreaux de faïence au rez-de-chaussée (entrée, sous le balcon)
        for a, b_, L, U, nrm, _ in rue[:2]:
            w0, w1 = L * 0.45, L * 0.95
            for i_ in range(int((w1 - w0) / 0.3)):
                for j_ in range(int(2.6 / 0.3)):
                    q_ = a + U * (w0 + (i_ + 0.5) * 0.3) + nrm * 0.03
                    t_ = trimesh.creation.box(extents=(0.29, 0.02, 0.29))
                    t_.apply_transform(trimesh.transformations.rotation_matrix(math.atan2(U[1], U[0]), (0, 0, 1)))
                    t_.apply_translation([q_[0], q_[1], floor0 + 0.1 + (j_ + 0.5) * 0.3])
                    extra.append(color(t_, (241, 237, 228) if (i_ + j_) % 2 else (208, 192, 166)))
    if R.get("grilles_rdc"):
        for ei, (a, b_, L, U, nrm, _) in enumerate(rue):
            nbay = max(1, int(round(L / BAY)))
            for j in range(nbay):
                if R.get("faience_rdc") and ei < 2 and (j + 0.5) / nbay > 0.45:
                    continue                                  # partie carrelée : l'entrée, pas de fenêtre grillagée
                q_ = a + U * (j + 0.5) * L / nbay + nrm * 0.02
                prop("grille_fer", q_[0], q_[1], floor0 + 0.9, math.atan2(nrm[1], nrm[0]) - math.pi / 2, fc)
    if R.get("cage_escalier_brique"):                         # cage d'escalier en briques, pas finie, sur le toit
        inner = p.buffer(-1.8)
        if not inner.is_empty:
            mids = np.array([(a + b_) / 2 for a, b_, *_ in rue])
            far = max(np.array(inner.exterior.coords if inner.geom_type == "Polygon" else max(inner.geoms, key=lambda g: g.area).exterior.coords),
                      key=lambda v: np.min(np.hypot(*(mids - v).T)))
            ztop = floor0 + n * STOREY
            cage = trimesh.creation.box(extents=(3.0, 3.0, 2.7)); cage.apply_translation([far[0], far[1], ztop + 1.35])
            extra.append(color(cage, (170, 112, 82)))
            hole = trimesh.creation.box(extents=(0.9, 3.04, 1.3)); hole.apply_translation([far[0], far[1], ztop + 1.5])
            extra.append(color(hole, (52, 40, 34)))


def _quads_tiles(c0, ux, uy, w, h, cell, pat):
    """panneau vertical carrelé (faïence) : quadrillage coloré par pat(i, j)"""
    ni, nj = max(1, int(w / cell)), max(1, int(h / cell))
    V, F, C = [], [], []
    for i in range(ni):
        for j in range(nj):
            a = np.array(c0) + np.array(ux) * (i * w / ni) + np.array(uy) * (j * h / nj)
            b_ = a + np.array(ux) * (w / ni); c_ = b_ + np.array(uy) * (h / nj); d_ = a + np.array(uy) * (h / nj)
            k = len(V); V += [a, b_, c_, d_]; F += [[k, k + 1, k + 2], [k, k + 2, k + 3]]
            col_ = pat(i, j); C += [col_, col_]
    m = trimesh.Trimesh(np.array(V), np.array(F), process=False)
    m.visual.face_colors = np.array([[*c, 255] for c in C], np.uint8)
    return m


def minaret_faience(cx, cy, z0, H, rot):
    """minaret carré couvert de faïence blanche et bleue, galerie vert sombre, lanternon et toit pyramidal vert
    (comme à la mosquée de Bir Chellouf)"""
    out = []
    s_ = 3.0; hs = H * 0.74
    blanc, bleu, bleu2, creme, vert, vert2 = (238, 238, 232), (40, 92, 172), (120, 165, 210), (226, 214, 184), (28, 66, 50), (46, 120, 76)
    pat = lambda i, j: bleu if (i + j) % 4 == 0 and (i - j) % 4 == 0 else bleu2 if (i + j) % 4 == 2 and (i - j) % 4 == 2 else blanc
    R_ = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]])
    loc = lambda x, y: (np.array([cx, cy]) + R_ @ np.array([x, y]))
    core = trimesh.creation.box(extents=(s_ - 0.02, s_ - 0.02, hs)); core.apply_transform(trimesh.transformations.rotation_matrix(rot, (0, 0, 1)))
    core.apply_translation([cx, cy, z0 + hs / 2]); out.append(color(core, creme))
    for k in range(4):                                         # 4 faces carrelées, bordures crème aux angles
        a_ = rot + k * math.pi / 2
        n_ = np.array([math.cos(a_), math.sin(a_)]); t_ = np.array([-math.sin(a_), math.cos(a_)])
        c0 = np.array([cx, cy]) + n_ * (s_ / 2 + 0.01) - t_ * (s_ / 2 - 0.25)
        out.append(_quads_tiles([c0[0], c0[1], z0 + 2.0], [t_[0], t_[1], 0], [0, 0, 1], s_ - 0.5, hs - 3.0, 0.3, pat))
        for j_ in range(2):                                    # fenêtres étroites
            q_ = np.array([cx, cy]) + n_ * (s_ / 2 + 0.03)
            w_ = trimesh.creation.box(extents=(0.06, 0.4, 0.9)); w_.apply_transform(trimesh.transformations.rotation_matrix(a_, (0, 0, 1)))
            w_.apply_translation([q_[0], q_[1], z0 + hs * (0.45 + 0.3 * j_)]); out.append(color(w_, (30, 34, 40)))
    zg = z0 + hs
    for ex_, h_, z_, c_ in ((4.0, 0.35, zg + 0.17, vert), (3.6, 0.25, zg - 0.2, creme)):
        g_ = trimesh.creation.box(extents=(ex_, ex_, h_)); g_.apply_transform(trimesh.transformations.rotation_matrix(rot, (0, 0, 1)))
        g_.apply_translation([cx, cy, z_]); out.append(color(g_, c_))
    for k in range(4):                                         # garde-corps de la galerie
        a_ = rot + k * math.pi / 2
        n_ = np.array([math.cos(a_), math.sin(a_)])
        q_ = np.array([cx, cy]) + n_ * 1.92
        r_ = trimesh.creation.box(extents=(0.1, 3.9, 0.9)); r_.apply_transform(trimesh.transformations.rotation_matrix(a_, (0, 0, 1)))
        r_.apply_translation([q_[0], q_[1], zg + 0.8]); out.append(color(r_, vert))
    ls, lh = 2.1, 3.6                                          # lanternon
    lan = trimesh.creation.box(extents=(ls, ls, lh)); lan.apply_transform(trimesh.transformations.rotation_matrix(rot, (0, 0, 1)))
    lan.apply_translation([cx, cy, zg + 0.35 + lh / 2]); out.append(color(lan, blanc))
    for k in range(4):
        a_ = rot + k * math.pi / 2
        n_ = np.array([math.cos(a_), math.sin(a_)])
        q_ = np.array([cx, cy]) + n_ * (ls / 2 + 0.02)
        o_ = trimesh.creation.box(extents=(0.06, 0.8, 1.6)); o_.apply_transform(trimesh.transformations.rotation_matrix(a_, (0, 0, 1)))
        o_.apply_translation([q_[0], q_[1], zg + 0.35 + 1.9]); out.append(color(o_, (24, 28, 32)))
    zt = zg + 0.35 + lh
    cor = trimesh.creation.box(extents=(2.7, 2.7, 0.3)); cor.apply_transform(trimesh.transformations.rotation_matrix(rot, (0, 0, 1)))
    cor.apply_translation([cx, cy, zt + 0.15]); out.append(color(cor, vert))
    pyr = trimesh.creation.cone(radius=1.85, height=2.6, sections=4)
    pyr.apply_transform(trimesh.transformations.rotation_matrix(rot + math.pi / 4, (0, 0, 1))); pyr.apply_translation([cx, cy, zt + 0.3])
    out.append(color(pyr, vert2))
    mat = trimesh.creation.cylinder(radius=0.04, height=1.6, sections=6); mat.apply_translation([cx, cy, zt + 3.4]); out.append(color(mat, (200, 170, 80)))
    for k, r_ in enumerate((0.16, 0.13, 0.1)):                 # « jamour » : boules dorées
        b_ = trimesh.creation.icosphere(subdivisions=1, radius=r_); b_.apply_translation([cx, cy, zt + 3.0 + k * 0.38]); out.append(color(b_, (210, 178, 82)))
    return out


def mosquee_reelle(p, base, R, road_near, out, extra):
    murs = hexrgb((R.get("murs") or ["#f6f5f0"])[0])
    h = int(R.get("etages", 2)) * STOREY
    out.append(prism(p, base, h + 0.4, murs, parapet=True))
    bleu = hexrgb(R.get("fenetres_arcs", "#2a5fae"))
    pr = shapely.geometry.polygon.orient(p, 1.0)
    c = np.array(pr.exterior.coords)
    for k in range(len(c) - 1):                                # rangée de fenêtres en arc, bleues, côté rue
        a, b_ = c[k], c[k + 1]
        L = float(np.hypot(*(b_ - a)))
        if L < 3:
            continue
        U = (b_ - a) / L; nrm = np.array([U[1], -U[0]])
        if not road_near.contains(Point(*((a + b_) / 2 + nrm * 4.0))):
            continue
        n_ = int(L // 2.3)
        for j in range(n_):
            q_ = a + U * (j + 0.5) * L / n_ + nrm * 0.04
            w_ = trimesh.creation.box(extents=(0.95, 0.06, 1.7)); w_.apply_transform(trimesh.transformations.rotation_matrix(math.atan2(U[1], U[0]), (0, 0, 1)))
            w_.apply_translation([q_[0], q_[1], base + 0.4 + 1.9]); extra.append(color(w_, bleu))
            ar = trimesh.creation.cylinder(radius=0.475, height=0.06, sections=12)
            ar.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
            ar.apply_transform(trimesh.transformations.rotation_matrix(math.atan2(U[1], U[0]), (0, 0, 1)))
            ar.apply_translation([q_[0], q_[1], base + 0.4 + 2.75]); extra.append(color(ar, bleu))
    m = R.get("minaret") or {}
    rp = R.get("rond_point")
    if rp:                                                     # minaret dans l'angle tourné vers le rond-point
        tgt = to_local(Point(rp["lon"], rp["lat"]))
        corner = min(np.array(p.exterior.coords[:-1]), key=lambda v: math.hypot(v[0] - tgt.x, v[1] - tgt.y))
        inner = p.buffer(-1.7)
        if not inner.is_empty:
            corner = np.array(nearest_points(inner, Point(*corner))[0].coords[0])
    else:
        corner = np.array(p.exterior.coords[0])
    e0 = np.array(p.minimum_rotated_rectangle.exterior.coords)
    rot = math.atan2(e0[1][1] - e0[0][1], e0[1][0] - e0[0][0])
    extra.extend(minaret_faience(float(corner[0]), float(corner[1]), base + 0.4, float(m.get("hauteur", 26)), rot))


def _box_on(q, U, z, w, h, depth, rgb, out, off=0.0):
    """boîte plaquée sur un mur : q point du nu du mur, U direction du mur, normale extérieure à droite"""
    nrm = np.array([U[1], -U[0]])
    b_ = trimesh.creation.box(extents=(w, depth, h))
    b_.apply_transform(trimesh.transformations.rotation_matrix(math.atan2(U[1], U[0]), (0, 0, 1)))
    c_ = q + nrm * (depth / 2 + off)
    b_.apply_translation([c_[0], c_[1], z + h / 2]); out.append(color(b_, rgb))


def _grille_on(q, U, z, w, h, rgb, out, off=0.06, arc=False, volutes=True):
    """grille / portail en fer forgé dessiné en vraie géométrie (barreaux, cadre, volutes, arc en haut)"""
    nrm = np.array([U[1], -U[0]]); ang = math.atan2(U[1], U[0])
    def bar(x0, z0, x1, z1, t=0.03):
        L = math.hypot(x1 - x0, z1 - z0)
        b_ = trimesh.creation.box(extents=(max(L, t), t, t))
        b_.apply_transform(trimesh.transformations.rotation_matrix(math.atan2(z1 - z0, x1 - x0), (0, -1, 0)))
        b_.apply_transform(trimesh.transformations.rotation_matrix(ang, (0, 0, 1)))
        c_ = q + U * ((x0 + x1) / 2) + nrm * off
        b_.apply_translation([c_[0], c_[1], z + (z0 + z1) / 2]); out.append(color(b_, rgb))
    for x0, z0, x1, z1 in ((-w / 2, 0, w / 2, 0), (-w / 2, h, w / 2, h), (-w / 2, 0, -w / 2, h), (w / 2, 0, w / 2, h), (-w / 2, h * 0.5, w / 2, h * 0.5)):
        bar(x0, z0, x1, z1, 0.045)
    for xx in np.arange(-w / 2 + 0.12, w / 2 - 0.05, 0.12):
        bar(xx, 0, xx, h, 0.02)
    if volutes:
        for cx in np.arange(-w / 2 + 0.2, w / 2 - 0.1, 0.3):
            for zc in (h * 0.5 + 0.15, h - 0.16):
                for k in range(8):
                    a0, a1 = 2 * math.pi * k / 8, 2 * math.pi * (k + 1) / 8
                    bar(cx + 0.09 * math.cos(a0), zc + 0.09 * math.sin(a0), cx + 0.09 * math.cos(a1), zc + 0.09 * math.sin(a1), 0.018)
    if arc:
        for k in range(10):
            a0, a1 = math.pi * k / 10, math.pi * (k + 1) / 10
            bar(-w / 2 * math.cos(a0) * -1 if False else w / 2 * math.cos(a0), h + 0.35 * math.sin(a0), w / 2 * math.cos(a1), h + 0.35 * math.sin(a1), 0.04)


def maison_detaillee(p, base, R, road_near, out, extra):
    """maison d'angle tunisienne refaite élément par élément d'après une photo (maison n° 55-57, Bir Chellouf) :
    rez-de-chaussée blanc (portes de garage, fenêtre grillagée, entrée carrelée et portail bleu, pilier n° 57),
    1er étage pêche avec soubassement de faïence et portes-fenêtres grillagées, balcon filant en porte-à-faux tout
    autour de l'angle avec garde-corps bleu, colonne d'angle, 2e étage crème en porte-à-faux avec petites fenêtres
    carrées encadrées, guirlande lumineuse, cage d'escalier en briques sur le toit."""
    S_ = STOREY
    murs = [hexrgb(c) for c in R.get("murs", ["#f3f1ec", "#efbd90", "#efe4cf"])]
    corn = hexrgb(R.get("corniche", "#f6f3ec"))
    bleu = (40, 88, 160); marine = (34, 40, 66); sombre = (28, 30, 36)
    f0 = base + 0.4
    d = float(R.get("porte_a_faux", 1.3))
    pr = shapely.geometry.polygon.orient(p, 1.0)
    c = np.array(pr.exterior.coords)
    E = []
    for k in range(len(c) - 1):
        a, b_ = c[k], c[k + 1]; L = float(np.hypot(*(b_ - a)))
        if L < 1.2:
            continue
        U = (b_ - a) / L; nrm = np.array([U[1], -U[0]])
        E.append(dict(a=a, b=b_, L=L, U=U, n=nrm, rue=road_near.contains(Point(*((a + b_) / 2 + nrm * 4.0)))))
    rue = [e for e in E if e["rue"]] or sorted(E, key=lambda e: -e["L"])[:2]
    # angle sur rue : fin d'un mur = début du suivant
    e1 = e2 = None
    for i in range(len(E)):
        A, B = E[i], E[(i + 1) % len(E)]
        if A["rue"] and B["rue"] and np.allclose(A["b"], B["a"], atol=0.05) and (A["U"][0] * B["U"][1] - A["U"][1] * B["U"][0]) > 0.3:
            e1, e2 = A, B
    if e1 is None:
        two = sorted(rue, key=lambda e: -e["L"])[:2]
        e1, e2 = two[0], two[-1]
    band = unary_union([LineString([e["a"] - e["U"] * 0.01, e["b"] + e["U"] * 0.01]).buffer(d + 0.05, cap_style=3) for e in (e1, e2)])
    strip = p.buffer(d, join_style=2).difference(p).intersection(band)
    big = unary_union([p, strip]).buffer(0)
    if big.geom_type != "Polygon":
        big = max(big.geoms, key=lambda g: g.area)
    # volumes : sans fenêtres dessinées par le shader (toutes les ouvertures sont modelées)
    out.append(prism(p, base, f0 + S_ - base, murs[0], parapet=False))
    out.append(prism(p, f0 + S_, S_, murs[1], parapet=False))
    out.append(prism(big, f0 + 2 * S_, S_ + 0.15, murs[2], parapet=True))
    for g_ in getattr(strip, "geoms", [strip]):                 # dalle du balcon
        if g_.geom_type == "Polygon" and g_.area > 0.3:
            m = trimesh.creation.extrude_polygon(g_, 0.24); m.apply_translation([0, 0, f0 + S_ - 0.24]); extra.append(color(m, corn))
    corner = e1["b"]
    oc = corner + (e1["n"] + e2["n"]) * d                       # angle extérieur du balcon
    for z0, z1, rgb in ((base, f0 + S_ - 0.24, (226, 214, 190)), (f0 + S_, f0 + 2 * S_, corn)):
        col_ = trimesh.creation.box(extents=(0.42, 0.42, z1 - z0)); col_.apply_translation([oc[0] - (e1["n"][0] + e2["n"][0]) * 0.21, oc[1] - (e1["n"][1] + e2["n"][1]) * 0.21, (z0 + z1) / 2])
        extra.append(color(col_, rgb))
    # garde-corps bleu sur le bord du balcon, coins compris
    for e in (e1, e2):
        a2 = e["a"] + e["n"] * (d - 0.05) - (e["U"] * d if e is e2 else 0)
        b2 = e["b"] + e["n"] * (d - 0.05) + (e["U"] * d if e is e1 else 0)
        L2 = float(np.hypot(*(b2 - a2))); nb = max(1, int(round(L2 / 3.0)))
        for j in range(nb):
            q_ = a2 + e["U"] * (j + 0.5) * L2 / nb
            prop("garde_corps", q_[0], q_[1], f0 + S_, math.atan2(e["n"][1], e["n"][0]) - math.pi / 2, 3)
    # guirlande lumineuse sous le porte-à-faux du 2e étage
    for e in (e1, e2):
        a2 = e["a"] + e["n"] * (d + 0.02); b2 = e["b"] + e["n"] * (d + 0.02)
        L2 = float(np.hypot(*(b2 - a2)))
        _box_on(a2 + e["U"] * L2 / 2, e["U"], f0 + 2 * S_ + 0.25, L2, 0.015, 0.015, (40, 40, 40), extra)
        for t_ in np.arange(0.3, L2, 0.55):
            _box_on(a2 + e["U"] * t_, e["U"], f0 + 2 * S_ + 0.16, 0.05, 0.07, 0.05, (248, 236, 200), extra)
    # 1er étage : soubassement de faïence (frise bleue en haut) et portes-fenêtres à grilles bleues
    pat = lambda i, j: (52, 96, 170) if j == 4 else (240, 238, 232) if (i + j) % 2 else (214, 222, 232)
    for e in (e1, e2):
        q0 = e["a"] + e["n"] * 0.012
        extra.append(_quads_tiles([q0[0], q0[1], f0 + S_], [e["U"][0], e["U"][1], 0], [0, 0, 1], e["L"], 1.0, 0.2, pat))
    def ouverture(e, t, z, w, h, grille=True, arc=False, cadre=None):
        q_ = e["a"] + e["U"] * t
        _box_on(q_, e["U"], z, w, h, 0.03, sombre, extra)
        if cadre:
            for zz, hh, ww in ((z - 0.08, 0.08, w + 0.24), (z + h, 0.1, w + 0.24)):
                _box_on(q_, e["U"], zz, ww, hh, 0.12, cadre, extra)
            for sx in (-1, 1):
                _box_on(q_ + e["U"] * sx * (w / 2 + 0.06), e["U"], z, 0.12, h, 0.12, cadre, extra)
        if grille:
            _grille_on(q_, e["U"], z, w, h, bleu, extra, arc=arc)
    for e, ts in ((e1, (0.25, 0.55)), (e2, (0.35, 0.72))):
        for t in ts:
            if e["L"] > 3:
                ouverture(e, e["L"] * t, f0 + S_ + 0.05, 1.15, 2.15)
    # 2e étage : petites fenêtres carrées encadrées, sur le mur de gauche seulement (comme sur la photo)
    for t in (0.2, 0.45, 0.7):
        q_ = e1["a"] + e1["U"] * e1["L"] * t + e1["n"] * d
        _box_on(q_, e1["U"], f0 + 2 * S_ + 1.2, 0.75, 0.8, 0.03, sombre, extra)
        for zz, hh, ww in ((f0 + 2 * S_ + 1.1, 0.1, 1.05), (f0 + 2 * S_ + 2.0, 0.1, 1.05)):
            _box_on(q_, e1["U"], zz, ww, hh, 0.14, corn, extra)
        for sx in (-1, 1):
            _box_on(q_ + e1["U"] * sx * 0.47, e1["U"], f0 + 2 * S_ + 1.2, 0.1, 0.8, 0.14, corn, extra)
    # rez-de-chaussée, mur de gauche : deux portes de garage marine, fenêtre à grille bleue ouvragée
    if e1["L"] > 6:
        for t in (1.3, 3.6):
            _box_on(e1["a"] + e1["U"] * t, e1["U"], f0 - 0.35, 2.0, 2.6, 0.05, marine, extra)
            _box_on(e1["a"] + e1["U"] * t, e1["U"], f0 - 0.35 + 2.6, 2.2, 0.12, 0.08, corn, extra)
    ouverture(e1, e1["L"] - 2.6, f0 + 0.9, 1.0, 1.2, cadre=corn)
    # mur de droite : entrée carrelée, portail double bleu à arc, pilier n° 57, muret
    t0, t1 = 0.6, min(e2["L"] - 0.5, 4.6)
    pat2 = lambda i, j: (232, 220, 196) if (i + j) % 3 else (184, 150, 112)
    q0 = e2["a"] + e2["U"] * t0 + e2["n"] * 0.012
    extra.append(_quads_tiles([q0[0], q0[1], f0 - 0.3], [e2["U"][0], e2["U"][1], 0], [0, 0, 1], t1 - t0, 2.7, 0.18, pat2))
    _grille_on(e2["a"] + e2["U"] * ((t0 + t1) / 2 + 0.3), e2["U"], f0 - 0.35, min(2.6, t1 - t0 - 0.4), 2.2, bleu, extra, off=0.35, arc=True)
    if e2["L"] > t1 + 0.6:
        _box_on(e2["a"] + e2["U"] * (t1 + 0.3), e2["U"], base, 0.55, f0 + 1.6 - base, 0.5, (246, 246, 244), extra)       # pilier
        _box_on(e2["a"] + e2["U"] * (t1 + 0.3), e2["U"], f0 + 1.2, 0.28, 0.2, 0.52, (250, 250, 250), extra)              # plaque « 57 »
    _box_on(oc, e2["U"], f0 + 1.0, 0.24, 0.18, 0.02, (250, 250, 250), extra, off=0.0)                                     # plaque « 55 »
    if R.get("cage_escalier_brique", True):
        far = max(np.array(p.exterior.coords[:-1]), key=lambda v: math.hypot(*(v - corner)))
        cen = far + (np.array(p.centroid.coords[0]) - far) / max(1e-6, math.hypot(*(np.array(p.centroid.coords[0]) - far))) * 2.2
        zt = f0 + 3 * S_ + 0.15
        cage = trimesh.creation.box(extents=(3.0, 3.0, 2.8)); cage.apply_translation([cen[0], cen[1], zt + 1.4]); extra.append(color(cage, (166, 112, 84)))
        for dx_, dy_ in ((1.52, 0), (0, 1.52)):
            h_ = trimesh.creation.box(extents=(0.05 if dx_ else 0.9, 0.9 if dx_ else 0.05, 1.0)); h_.apply_translation([cen[0] + dx_, cen[1] + dy_, zt + 1.6])
            extra.append(color(h_, (40, 30, 26)))


def chemins_de_fer(W):
    """voies ferrées (lignes continues, pour faire rouler les trains) et passages à niveau (croisements voie / route)"""
    try:
        rails = [g for g in W.get("rails", []) if g.geom_type in ("LineString", "MultiLineString")]
        if not rails:
            return {"rails": [], "passages": []}
        merged = shapely.ops.linemerge(unary_union(rails))
        lines = [g for g in getattr(merged, "geoms", [merged]) if g.length > 150]
        out_l = [[[round(x, 1), round(y, 1)] for x, y in g.simplify(1.5).coords] for g in lines]
        roads = [r[0] for r in W["roads"] if r[1] in URBAN_ROADS or r[1] in ("service", "motorway", "unknown")]
        rt = shapely.STRtree(roads)
        pas = []
        for g in lines:
            for i in rt.query(g, predicate="intersects"):
                x_ = g.intersection(roads[i])
                for pt in getattr(x_, "geoms", [x_]):
                    if pt.geom_type != "Point":
                        continue
                    if any(math.hypot(pt.x - a, pt.y - b) < 25 for a, b, *_ in pas):
                        continue
                    d_ = g.project(pt)
                    a_, b_ = g.interpolate(max(0, d_ - 3)), g.interpolate(min(g.length, d_ + 3))
                    pas.append([round(pt.x, 1), round(pt.y, 1), round(math.atan2(b_.y - a_.y, b_.x - a_.x), 3)])
        print(f"  voies ferrées : {len(out_l)} lignes, {sum(g.length for g in lines) / 1000:.1f} km, {len(pas)} passages à niveau")
        return {"rails": out_l, "passages": pas}
    except Exception as ex:
        print(f"  voies ferrées non exportées : {ex}")
        return {"rails": [], "passages": []}


def tree_mesh(rnd, x, y, kind):
    z = float(H(x, y))
    k_ = "tree" if kind == "street_tree" else ("bush" if kind.startswith("bush") else kind)
    sc = {"eucalyptus": rnd.uniform(0.8, 1.25), "palm": rnd.uniform(0.8, 1.2), "washingtonia": rnd.uniform(0.75, 1.25), "phoenix": rnd.uniform(0.8, 1.2), "araucaria": rnd.uniform(0.8, 1.25), "ficus": rnd.uniform(0.9, 1.1)}.get(k_, rnd.uniform(0.75, 1.25))
    prop(k_, x, y, z, rnd.uniform(0, 6.283), round(sc, 2))
    return []
    if kind == "palm":
        h = rnd.uniform(6, 9)
        a = trimesh.creation.cylinder(radius=0.25, height=h, sections=6); a.apply_translation((x, y, z + h / 2))
        b = trimesh.creation.cone(radius=2.6, height=1.6, sections=7)
        b.apply_transform(trimesh.transformations.rotation_matrix(math.pi, (1, 0, 0))); b.apply_translation((x, y, z + h + 0.8))
        return [color(a, (120, 92, 60)), color(b, (62, 128, 58))]
    if kind == "araucaria":  # pin de Norfolk : grand, étagé, très présent sur les ronds-points et avenues de Nabeul
        h = rnd.uniform(11, 16)
        out = [color(trimesh.creation.cylinder(radius=0.22, height=h, sections=6), (110, 86, 64))]
        out[0].apply_translation((x, y, z + h / 2))
        for t_ in np.linspace(0.3, 0.95, 6):
            r_ = (1 - t_) * 3.2 + 0.5
            tier = trimesh.creation.cone(radius=r_, height=1.1, sections=8)
            tier.apply_translation((x, y, z + h * t_))
            out.append(color(tier, (48, 92, 52)))
        return out
    if kind in ("bush", "bush_lit"):  # bush_lit : posé au fond du lit de l'oued (1,6 m plus bas)
        b = trimesh.creation.icosphere(subdivisions=0, radius=rnd.uniform(0.8, 1.4))
        b.apply_translation((x, y, z + (-1.0 if kind == "bush_lit" else 0.5)))
        return [color(b, (110, 128, 76))]
    if kind == "ficus":      # ficus taillé en boîte, houppier large et plat : les rangées forment une voûte continue
        h = rnd.uniform(2.3, 2.8)
        a = trimesh.creation.cylinder(radius=0.2, height=h + 0.6, sections=6); a.apply_translation((x, y, z + (h + 0.6) / 2))
        b = trimesh.creation.icosphere(subdivisions=1, radius=1.0)
        b.apply_scale((3.3, 3.3, 1.35)); b.apply_translation((x, y, z + h + 1.2))
        w_ = trimesh.creation.cylinder(radius=0.23, height=1.3, sections=6); w_.apply_translation((x, y, z + 0.65))
        return [color(a, (120, 100, 80)), color(b, (60, 104, 56)), color(w_, (244, 244, 240))]
    if kind == "street_tree":
        kind = "tree"
    h = rnd.uniform(2.5, 4) if kind == "tree" else rnd.uniform(1.6, 2.4)   # "olive" : arbre de verger, plus bas
    r = rnd.uniform(1.6, 2.6) if kind == "tree" else rnd.uniform(1.3, 1.9)
    a = trimesh.creation.cylinder(radius=0.18, height=h, sections=5); a.apply_translation((x, y, z + h / 2))
    b = trimesh.creation.icosphere(subdivisions=1, radius=r); b.apply_translation((x, y, z + h + r * 0.6))
    b.vertices[:, 2] = b.vertices[:, 2] * 0.85 + (z + h + r * 0.6) * 0.15            # houppier un peu aplati, comme les ficus de rue
    out = [color(a, (110, 86, 60)), color(b, (78, 120, 62) if kind == "tree" else (120, 136, 88))]
    if kind in ("tree", "street_tree"):                                             # tronc chaulé en blanc, comme dans les rues de Nabeul
        w_ = trimesh.creation.cylinder(radius=0.21, height=1.2, sections=6); w_.apply_translation((x, y, z + 0.6))
        out.append(color(w_, (244, 244, 240)))
    return out


def mosque_parts(p, base, h, rnd, b=None):
    """mosquée de quartier à la tunisienne : coupole sur la salle de prière et minaret carré.
    Position et hauteur du minaret : celles d'OpenStreetMap quand elles sont cartographiées.
    Trois styles observés au Cap Bon : traditionnel (fût blanc, toit pyramidal de tuiles vertes),
    moderne (fût élancé à bandeaux de céramique, lanternon octogonal), petit (fût court crénelé)."""
    b = b or {}
    out = []
    W_ = (250, 248, 242)
    top = base + h
    inner = p.buffer(-2)
    c = (inner if not inner.is_empty else p).representative_point()
    style = b.get("mstyle", rnd.randrange(3))
    green = b.get("mgreen", rnd.random() < 0.35)
    r = max(2.5, min(7.0, math.sqrt(p.area) / 3.2))
    dome = trimesh.creation.icosphere(subdivisions=3, radius=r)
    dome.vertices[:, 2] = np.maximum(dome.vertices[:, 2], 0) * (0.85 if style != 1 else 1.0)
    dome.apply_translation((c.x, c.y, top + 0.9))
    drum = trimesh.creation.cylinder(radius=r * 1.02, height=1.2, sections=24); drum.apply_translation((c.x, c.y, top + 0.6))
    fin = trimesh.creation.cylinder(radius=0.05, height=1.2, sections=6); fin.apply_translation((c.x, c.y, top + 0.9 + r * 0.9 + 0.6))
    out += [color(drum, W_), color(dome, (52, 136, 84) if green else (240, 238, 228)), color(fin, (200, 170, 60))]
    band = p.exterior.buffer(0.1, cap_style=2, join_style=2)
    try:
        bm = trimesh.creation.extrude_polygon(band, 0.3); bm.apply_translation((0, 0, top - 0.35))
        out.append(color(bm, (46, 120, 80) if green else (34, 100, 176)))
    except Exception:
        pass
    # minaret : point OpenStreetMap s'il existe, sinon le coin le plus éloigné de la coupole
    if b.get("minaret"):
        mx, my = b["minaret"]
    else:
        corner = max(p.exterior.coords[:-1], key=lambda q: math.dist(q, (c.x, c.y)))
        mx, my = corner
        vx, vy = c.x - mx, c.y - my
        L = math.hypot(vx, vy) or 1
        mx, my = mx + vx / L * 2.6, my + vy / L * 2.6
    side = {0: 3.6, 1: 3.0, 2: 2.8}[style]
    total = b.get("minaret_h") or (h + {0: rnd.uniform(11, 16), 1: rnd.uniform(16, 24), 2: rnd.uniform(5, 8)}[style])
    hm = max(h + 3, total - {0: 4.5, 1: 6.0, 2: 3.2}[style])           # hauteur du fût (le reste : balcon, lanternon, toit)
    shaft = trimesh.creation.box(extents=(side, side, hm)); shaft.apply_translation((mx, my, base + hm / 2))
    parts = [color(shaft, (240, 236, 226) if style != 1 else (232, 222, 200))]
    if style == 1:      # bandeaux de céramique bleue et verte tous les 4 m
        for z in np.arange(base + 3, base + hm - 1, 4.0):
            bd = trimesh.creation.box(extents=(side + 0.08, side + 0.08, 0.45)); bd.apply_translation((mx, my, z))
            parts.append(color(bd, (34, 100, 176) if int(z) % 2 else (46, 130, 90)))
    balc = trimesh.creation.box(extents=(side + 0.9, side + 0.9, 0.35)); balc.apply_translation((mx, my, base + hm + 0.15))
    parts.append(color(balc, W_))
    for dx in (-1, 0, 1):  # merlons sur les 4 côtés
        for sx, sy in ((dx, -1), (dx, 1), (-1, dx), (1, dx)):
            mer = trimesh.creation.box(extents=(0.5, 0.5, 0.7))
            mer.apply_translation((mx + sx * (side + 0.6) / 2, my + sy * (side + 0.6) / 2, base + hm + 0.65))
            parts.append(color(mer, W_))
    if style == 2:      # petit minaret : simple lanterne et petite coupole
        lan = trimesh.creation.box(extents=(side * 0.6, side * 0.6, 1.8)); lan.apply_translation((mx, my, base + hm + 1.2))
        cap = trimesh.creation.icosphere(subdivisions=2, radius=side * 0.32); cap.vertices[:, 2] = np.maximum(cap.vertices[:, 2], 0)
        cap.apply_translation((mx, my, base + hm + 2.1)); ztop = base + hm + 2.1 + side * 0.32
        parts += [color(lan, W_), color(cap, (52, 136, 84) if green else W_)]
    elif style == 1:    # lanternon octogonal et bulbe
        lan = trimesh.creation.cylinder(radius=side * 0.38, height=3.2, sections=8); lan.apply_translation((mx, my, base + hm + 1.9))
        cap = trimesh.creation.icosphere(subdivisions=2, radius=side * 0.4); cap.vertices[:, 2] = np.maximum(cap.vertices[:, 2], 0) * 1.4
        cap.apply_translation((mx, my, base + hm + 3.5)); ztop = base + hm + 3.5 + side * 0.56
        parts += [color(lan, W_), color(cap, (52, 136, 84))]
    else:               # traditionnel : lanternon carré et toit pyramidal de tuiles vertes
        lan = trimesh.creation.box(extents=(side * 0.55, side * 0.55, 2.6)); lan.apply_translation((mx, my, base + hm + 1.6))
        cap = trimesh.creation.cone(radius=side * 0.48, height=1.7, sections=4)
        cap.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 4, (0, 0, 1))); cap.apply_translation((mx, my, base + hm + 2.9))
        ztop = base + hm + 4.6
        parts += [color(lan, W_), color(cap, (46, 120, 80))]
    rod = trimesh.creation.cylinder(radius=0.06, height=1.4, sections=6); rod.apply_translation((mx, my, ztop + 0.6))
    cres = trimesh.creation.torus(major_radius=0.25, minor_radius=0.05, major_sections=10, minor_sections=4)
    cres.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0))); cres.apply_translation((mx, my, ztop + 1.45))
    parts += [color(rod, (200, 170, 60)), color(cres, (200, 170, 60))]
    # fenêtres hautes et étroites du minaret (une par face, tous les 3,5 m)
    for z in np.arange(base + min(h, hm) + 1.5, base + hm - 1.5, 3.5):
        for ang in (0, 90, 180, 270):
            wv = trimesh.creation.box(extents=(0.5, 0.12, 1.3))
            wv.apply_transform(trimesh.transformations.rotation_matrix(math.radians(ang), (0, 0, 1)))
            ox, oy = math.sin(math.radians(ang)) * side / 2, -math.cos(math.radians(ang)) * side / 2
            wv.apply_translation((mx + ox * 1.02, my + oy * 1.02, z))
            parts.append(color(wv, (40, 50, 60)))
    return out + parts


def roof_equipment(p, top, floors, rnd):
    """ce qu'on voit sur les toits-terrasses de Nabeul : citernes, paraboles, antennes, cage d'escalier, fers d'attente"""
    out = []
    inner = p.buffer(-1.0)
    if inner.is_empty or inner.area < 8:
        return out
    x0, y0, x1, y1 = inner.bounds

    def spot(margin=0.0):
        for _ in range(12):
            pt = Point(rnd.uniform(x0, x1), rnd.uniform(y0, y1))
            if inner.buffer(-margin).contains(pt):
                return pt.x, pt.y
        return None

    if floors >= 1 and p.area > 55 and rnd.random() < 0.6:          # cage d'escalier qui débouche sur la terrasse
        q_ = spot(1.4)
        if q_:
            a = rnd.uniform(0, 180)
            cg = trimesh.creation.box(extents=(2.4, 2.8, 2.4))
            cg.apply_transform(trimesh.transformations.rotation_matrix(math.radians(a), (0, 0, 1)))
            cg.apply_translation((q_[0], q_[1], top + 1.2))
            out.append(color(cg, (238, 236, 230)))
            dr = trimesh.creation.box(extents=(0.9, 0.08, 2.0))
            dr.apply_transform(trimesh.transformations.rotation_matrix(math.radians(a), (0, 0, 1)))
            dr.apply_translation((q_[0] + math.sin(math.radians(a)) * 1.42, q_[1] - math.cos(math.radians(a)) * 1.42, top + 1.0))
            out.append(color(dr, (31, 94, 168)))
    for _ in range(1 if rnd.random() < 0.75 else 2 if rnd.random() < 0.4 else 0):   # citerne d'eau (plastique noir, blanc ou bleu)
        q_ = spot(0.6)
        if q_:
            r_ = rnd.uniform(0.45, 0.6)
            ct = trimesh.creation.cylinder(radius=r_, height=1.1, sections=10)
            ct.apply_translation((q_[0], q_[1], top + 0.35 + 0.55))
            st = trimesh.creation.box(extents=(r_ * 2.1, r_ * 2.1, 0.35)); st.apply_translation((q_[0], q_[1], top + 0.17))
            out += [color(ct, rnd.choice([(40, 40, 42), (40, 40, 42), (230, 230, 226), (60, 110, 170)])), color(st, (170, 166, 158))]
    if rnd.random() < 0.55:                                          # parabole tournée vers le sud
        q_ = spot(0.4)
        if q_:
            d_ = trimesh.creation.cylinder(radius=0.42, height=0.06, sections=12)
            d_.apply_transform(trimesh.transformations.rotation_matrix(math.radians(60), (1, 0, 0)))
            d_.apply_translation((q_[0], q_[1], top + 0.9))
            m_ = trimesh.creation.cylinder(radius=0.03, height=0.9, sections=4); m_.apply_translation((q_[0], q_[1], top + 0.45))
            out += [color(d_, (226, 226, 222)), color(m_, (120, 120, 120))]
    if rnd.random() < 0.3:                                           # vieille antenne râteau
        q_ = spot(0.3)
        if q_:
            m_ = trimesh.creation.cylinder(radius=0.03, height=3.0, sections=4); m_.apply_translation((q_[0], q_[1], top + 1.5))
            out.append(color(m_, (110, 110, 110)))
            for zz in (2.4, 2.75):
                b_ = trimesh.creation.box(extents=(1.2, 0.03, 0.03)); b_.apply_translation((q_[0], q_[1], top + zz))
                out.append(color(b_, (110, 110, 110)))
    if rnd.random() < 0.35:                                          # chauffe-eau solaire (panneau incliné vers le sud + ballon), très courant vu du drone
        q_ = spot(1.2)
        if q_:
            pn = trimesh.creation.box(extents=(1.9, 1.05, 0.06))
            pn.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-40), (1, 0, 0)))
            pn.apply_translation((q_[0], q_[1] - 0.2, top + 0.65))
            bl = trimesh.creation.cylinder(radius=0.26, height=1.9, sections=10)
            bl.apply_transform(trimesh.transformations.rotation_matrix(math.radians(90), (0, 1, 0)))
            bl.apply_translation((q_[0], q_[1] + 0.45, top + 1.15))
            pd = trimesh.creation.box(extents=(1.8, 1.0, 0.05)); pd.apply_translation((q_[0], q_[1] + 0.1, top + 0.03))
            out += [color(pn, (38, 52, 78)), color(bl, (214, 214, 210)), color(pd, (150, 150, 150))]
    if rnd.random() < 0.4:                                           # bidons d'eau bleus
        for _ in range(rnd.randint(1, 3)):
            q_ = spot(0.6)
            if q_:
                bd = trimesh.creation.cylinder(radius=0.33, height=0.9, sections=10); bd.apply_translation((q_[0], q_[1], top + 0.45))
                out.append(color(bd, (28, 78, 168)))
    if rnd.random() < 0.3:                                           # étendoir à linge : deux poteaux en T et des fils
        q_ = spot(2.0)
        if q_:
            a_ = rnd.uniform(0, math.pi)
            dx, dy = math.cos(a_) * 1.6, math.sin(a_) * 1.6
            for sg in (-1, 1):
                po = trimesh.creation.box(extents=(0.06, 0.06, 1.8)); po.apply_translation((q_[0] + sg * dx, q_[1] + sg * dy, top + 0.9))
                tb = trimesh.creation.box(extents=(0.9, 0.05, 0.05)); tb.apply_transform(trimesh.transformations.rotation_matrix(a_ + math.pi / 2, (0, 0, 1)))
                tb.apply_translation((q_[0] + sg * dx, q_[1] + sg * dy, top + 1.78)); out += [color(po, (120, 120, 124)), color(tb, (120, 120, 124))]
            for off in (-0.35, 0.0, 0.35):
                fl = trimesh.creation.box(extents=(3.2, 0.015, 0.015)); fl.apply_transform(trimesh.transformations.rotation_matrix(a_, (0, 0, 1)))
                fl.apply_translation((q_[0] - math.sin(a_) * off, q_[1] + math.cos(a_) * off, top + 1.76)); out.append(color(fl, (60, 60, 60)))
    if floors <= 2 and rnd.random() < 0.18:                          # fers d'attente : l'étage suivant n'est pas encore construit
        for cx, cy in list(p.minimum_rotated_rectangle.exterior.coords)[:-1]:
            pt = nearest_points(inner, Point(cx, cy))[0]
            for dx, dy in ((0, 0), (0.12, 0), (0, 0.12), (0.12, 0.12)):
                rb = trimesh.creation.cylinder(radius=0.02, height=1.1, sections=3)
                rb.apply_translation((pt.x + dx, pt.y + dy, top + 0.55))
                out.append(color(rb, (90, 60, 45)))
            pl = trimesh.creation.box(extents=(0.35, 0.35, 0.25)); pl.apply_translation((pt.x + 0.06, pt.y + 0.06, top + 0.12))
            out.append(color(pl, (186, 182, 172)))
    return out


def tile_roof(p, top):
    """toit à quatre pans en tuiles rouges sur le rectangle englobant (villas), avec un petit débord"""
    r = p.minimum_rotated_rectangle.buffer(0.35, join_style=2).minimum_rotated_rectangle
    c = list(r.exterior.coords)[:4]
    e0 = math.dist(c[0], c[1]); e1 = math.dist(c[1], c[2])
    if e0 < e1:
        c = c[1:] + c[:1]; e0, e1 = e1, e0
    ux, uy = (c[1][0] - c[0][0]) / e0, (c[1][1] - c[0][1]) / e0
    mx, my = sum(q[0] for q in c) / 4, sum(q[1] for q in c) / 4
    half = max(0.0, (e0 - e1) / 2); hgt = min(2.6, e1 * 0.32)
    a = (mx - ux * half, my - uy * half, top + hgt); b_ = (mx + ux * half, my + uy * half, top + hgt)
    v = [(q[0], q[1], top) for q in c] + [a, b_]
    f = [[0, 1, 5], [0, 5, 4], [1, 2, 5], [2, 3, 4], [2, 4, 5], [3, 0, 4]]
    V = np.array(v, float); F = np.array(f)
    nz = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])[:, 2]
    F[nz < 0] = F[nz < 0][:, ::-1]                                   # toutes les faces vers le ciel
    return color(trimesh.Trimesh(V, F, process=False), (176, 82, 52))


def _quad_mesh(corners, uv, tex):
    """quadrilatère texturé (pour les monuments faits sur mesure)"""
    v = np.array(corners, float)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    return trimesh.Trimesh(v, f, visual=trimesh.visual.TextureVisuals(uv=np.array(uv, float), image=tex), process=False)


_TEX = {}


def monument_tex(name):
    if name not in _TEX:
        from PIL import Image
        _TEX[name] = Image.open(os.path.join(ROOT, "web", "assets", "monuments", name)).convert("RGB")
    return _TEX[name]


def sidi_achour(p, base, h, rnd):
    """mosquée Sidi Achour (Nabeul) d'après photo : minaret carré très élancé habillé de losanges coufiques,
    base en céramique, lanternon à deux étages d'arcades en brique, toit pyramidal ; coupole blanche côtelée ;
    arcades à claveaux bleus et blancs, bandeau bleu en haut des murs"""
    out, tex_parts = [], []
    top = base + h
    inner = p.buffer(-2)
    c = (inner if not inner.is_empty else p).representative_point()
    # coupole côtelée
    r = max(3.0, min(6.5, math.sqrt(p.area) / 3.4))
    dome = trimesh.creation.icosphere(subdivisions=4, radius=r)
    v = dome.vertices
    az = np.arctan2(v[:, 1], v[:, 0])
    k = 1 + 0.045 * np.cos(az * 16) * np.clip(v[:, 2] / r, 0, 1) ** 0.5
    v[:, 0] *= k; v[:, 1] *= k
    v[:, 2] = np.maximum(v[:, 2], 0) * 0.95
    dome.vertices = v
    dome.apply_translation((c.x, c.y, top + 1.4))
    drum = trimesh.creation.cylinder(radius=r * 1.03, height=1.4, sections=32); drum.apply_translation((c.x, c.y, top + 0.7))
    fin = trimesh.creation.icosphere(subdivisions=1, radius=0.35); fin.apply_translation((c.x, c.y, top + 1.4 + r * 0.95 + 0.3))
    out += [color(drum, (246, 245, 240)), color(dome, (242, 238, 226)), color(fin, (40, 110, 180))]
    # bandeau bleu au sommet des murs
    band = p.exterior.buffer(0.12, cap_style=2, join_style=2)
    try:
        bm = trimesh.creation.extrude_polygon(band, 0.45); bm.apply_translation((0, 0, top - 0.5))
        out.append(color(bm, (34, 100, 176)))
    except Exception:
        pass
    # arcades : sur le plus long côté, ouvertures sombres bordées de claveaux bleus et blancs
    ext = list(p.exterior.coords)
    a, e = max(zip(ext[:-1], ext[1:]), key=lambda ab: math.dist(*ab))
    Ln = math.dist(a, e); ux, uy = (e[0] - a[0]) / Ln, (e[1] - a[1]) / Ln
    nx, ny = uy, -ux
    if Point((a[0] + e[0]) / 2 + nx * 0.6, (a[1] + e[1]) / 2 + ny * 0.6).within(p):
        nx, ny = -nx, -ny
    ang = math.atan2(uy, ux)
    n_arc = max(2, int(Ln // 4.2))
    for i_ in range(n_arc):
        t = (i_ + 0.5) / n_arc * Ln
        cx, cy = a[0] + ux * t + nx * 0.05, a[1] + uy * t + ny * 0.05
        op = trimesh.creation.box(extents=(2.2, 0.12, 3.0))
        op.apply_transform(trimesh.transformations.rotation_matrix(ang, (0, 0, 1))); op.apply_translation((cx, cy, base + 0.4 + 1.5))
        out.append(color(op, (70, 64, 58)))
        for j_ in range(9):                                            # claveaux alternés autour de l'arc
            th = math.pi * j_ / 8
            vx, vz = -math.cos(th) * 1.25, math.sin(th) * 0.9
            vs = trimesh.creation.box(extents=(0.32, 0.14, 0.32))
            vs.apply_translation((vx, 0, 0))
            vs.apply_transform(trimesh.transformations.rotation_matrix(ang, (0, 0, 1)))
            vs.apply_translation((cx, cy, base + 0.4 + 3.0 + vz))
            out.append(color(vs, (34, 100, 176) if j_ % 2 else (248, 248, 246)))
    # minaret : au coin le plus éloigné de la coupole
    corner = max(p.exterior.coords[:-1], key=lambda q_: math.dist(q_, (c.x, c.y)))
    mx, my = corner
    vx, vy = c.x - mx, c.y - my
    L_ = math.hypot(vx, vy) or 1
    mx, my = mx + vx / L_ * 3.0, my + vy / L_ * 3.0
    s2 = 2.1                                   # demi-côté : 4,2 m
    z0 = base + 0.4
    hb, hf = 4.5, 26.0                         # base en céramique, fût à losanges
    fut, cer = monument_tex("sidi_achour_fut.jpg"), monument_tex("sidi_achour_base.jpg")
    for (sx, sy), (ex, ey) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
        A = (mx + sx * s2, my + sy * s2); B = (mx + ex * s2, my + ey * s2)
        tex_parts.append(_quad_mesh([(*A, z0), (*B, z0), (*B, z0 + hb), (*A, z0 + hb)], [(0, 0), (1, 0), (1, 1), (0, 1)], cer))
        tex_parts.append(_quad_mesh([(*A, z0 + hb), (*B, z0 + hb), (*B, z0 + hb + hf), (*A, z0 + hb + hf)],
                                    [(0, 0), (1, 0), (1, 1), (0, 1)], fut))
    zt = z0 + hb + hf
    core = trimesh.creation.box(extents=(2 * s2 - 0.05, 2 * s2 - 0.05, hb + hf)); core.apply_translation((mx, my, z0 + (hb + hf) / 2))
    out.append(color(core, (226, 220, 206)))
    # corniche verte puis lanternon en brique à deux étages d'arcades
    for zz, sz, hh, col in ((zt, 2 * s2 + 0.5, 0.35, (40, 96, 70)), (zt + 0.35, 2 * s2 + 0.2, 3.0, (186, 128, 94)),
                            (zt + 3.35, 2 * s2 + 0.7, 0.3, (232, 226, 210)), (zt + 3.65, 2 * s2 - 0.6, 2.6, (190, 132, 98)),
                            (zt + 6.25, 2 * s2 - 0.2, 0.3, (232, 226, 210))):
        bx_ = trimesh.creation.box(extents=(sz, sz, hh)); bx_.apply_translation((mx, my, zz + hh / 2))
        out.append(color(bx_, col))
    for zz, sz, n_, hh in ((zt + 0.8, 2 * s2 + 0.2, 4, 1.9), (zt + 4.0, 2 * s2 - 0.6, 3, 1.7)):   # arcades sombres du lanternon
        for side_ in range(4):
            angs = math.pi / 2 * side_
            for kk in range(n_):
                off = (kk + 0.5) / n_ * sz - sz / 2
                ar = trimesh.creation.box(extents=(sz / n_ * 0.55, 0.1, hh))
                ar.apply_translation((off, -sz / 2 - 0.02, 0))
                ar.apply_transform(trimesh.transformations.rotation_matrix(angs, (0, 0, 1)))
                ar.apply_translation((mx, my, zz + hh / 2))
                out.append(color(ar, (60, 46, 40)))
    for cx_, cy_ in ((-1, -1), (1, -1), (1, 1), (-1, 1)):            # petits merlons aux angles
        mr = trimesh.creation.box(extents=(0.4, 0.4, 0.6))
        mr.apply_translation((mx + cx_ * (s2 + 0.15), my + cy_ * (s2 + 0.15), zt + 3.95))
        out.append(color(mr, (232, 226, 210)))
    roof = trimesh.creation.cone(radius=(s2 - 0.1) * 1.3, height=2.6, sections=8)
    roof.apply_translation((mx, my, zt + 6.55))
    rod = trimesh.creation.cylinder(radius=0.06, height=1.6, sections=6); rod.apply_translation((mx, my, zt + 9.9))
    cres = trimesh.creation.torus(major_radius=0.35, minor_radius=0.06, major_sections=12, minor_sections=4)
    cres.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0))); cres.apply_translation((mx, my, zt + 10.9))
    out += [color(roof, (120, 96, 60)), color(rod, (200, 170, 60)), color(cres, (200, 170, 60))]
    return out, tex_parts


def jarre(x, y, hm=9.0):
    """jarre géante de Nabeul (d'après la vidéo) : socle carrelé, pied fin, grande vasque en mosaïque, fruits rouges au sommet"""
    z = float(H(x, y))
    k = hm / 9.0
    prof = [(0.01, 0), (3.2, 0), (3.2, 0.55), (2.6, 0.6), (2.6, 0.9), (0.9, 1.0), (0.55, 1.6), (0.45, 3.0), (0.6, 4.2),
            (0.95, 4.8), (1.6, 5.4), (2.6, 6.2), (3.1, 6.9), (3.2, 7.3), (2.9, 7.6), (2.4, 7.7), (0.01, 7.75)]
    prof = [(r * k, h * k) for r, h in prof]
    m = trimesh.creation.revolve(np.array(prof), sections=40)
    fz = m.triangles_center[:, 2] / k
    ang = np.arctan2(m.triangles_center[:, 1], m.triangles_center[:, 0])
    pal = np.array([(30, 80, 150), (240, 236, 220), (226, 176, 50), (40, 130, 90), (200, 60, 40), (60, 140, 200)])
    band = (np.floor(fz / 0.35).astype(int) + (np.floor(ang / (np.pi / 10)).astype(int) % 2) * (fz > 4.2)) % len(pal)
    cols = pal[band]
    cols[fz < 1.0] = (236, 234, 226)                     # socle carrelé blanc
    m.visual.face_colors = np.column_stack([cols, np.full(len(cols), 255)]).astype(np.uint8)
    m.apply_translation((x, y, z))
    out = [m]
    rnd = random.Random(7)
    for _ in range(14):                                  # fruits rouges posés sur la vasque
        a_, r_ = rnd.uniform(0, 2 * math.pi), rnd.uniform(0, 2.1 * k)
        f = trimesh.creation.icosphere(subdivisions=1, radius=0.42 * k)
        f.apply_translation((x + math.cos(a_) * r_, y + math.sin(a_) * r_, z + 7.9 * k + rnd.uniform(0, 0.4)))
        out.append(color(f, (240, 130, 24)))   # des oranges, d'après la vidéo
    ring = trimesh.creation.cylinder(radius=4.6 * k, height=0.25, sections=40); ring.apply_translation((x, y, z + 0.12))
    out.append(color(ring, (232, 230, 222)))
    return out


def _box(ex, ey, ez, cx, cy, cz, ang, col):
    b_ = trimesh.creation.box(extents=(ex, ey, ez))
    b_.apply_transform(trimesh.transformations.rotation_matrix(ang, (0, 0, 1)))
    b_.apply_translation((cx, cy, cz))
    return color(b_, col)


CAR_COLS = [(238, 196, 40)] * 5 + [(240, 240, 238)] * 6 + [(170, 172, 176)] * 3 + [(110, 112, 118)] * 2 + \
           [(30, 30, 34)] * 2 + [(150, 30, 30), (40, 70, 140)]


def car(x, y, ang, rnd):
    """voiture garée (dont les taxis jaunes omniprésents à Nabeul)"""
    z = float(H(x, y))
    ci = rnd.randrange(len(CAR_COLS))
    prop("car", x, y, z, ang, ci)
    return []
    col = CAR_COLS[ci]
    ca, sa = math.cos(ang), math.sin(ang)
    out = [_box(4.1, 1.75, 0.7, x, y, z + 0.6, ang, col),
           _box(2.2, 1.6, 0.6, x - ca * 0.2, y - sa * 0.2, z + 1.25, ang, (44, 52, 60)),
           _box(2.0, 1.62, 0.08, x - ca * 0.2, y - sa * 0.2, z + 1.58, ang, col)]
    for dx, dy in ((1.3, 0.8), (1.3, -0.8), (-1.3, 0.8), (-1.3, -0.8)):
        out.append(_box(0.62, 0.24, 0.62, x + ca * dx - sa * dy, y + sa * dx + ca * dy, z + 0.31, ang, (24, 24, 26)))
    if col == (238, 196, 40):          # lanterne de taxi
        out.append(_box(0.5, 0.25, 0.18, x - ca * 0.2, y - sa * 0.2, z + 1.71, ang, (240, 240, 236)))
    return out


def lamp_double(x, y, ang):
    """grand lampadaire blanc à deux bras, comme sur la corniche"""
    z = float(H(x, y))
    prop("lamp2", x, y, z, ang, 0)
    return []
    pole = trimesh.creation.cylinder(radius=0.11, height=9.0, sections=8); pole.apply_translation((x, y, z + 4.5))
    out = [color(pole, (236, 236, 232))]
    for sgn in (-1, 1):
        nx, ny = -math.sin(ang) * sgn, math.cos(ang) * sgn
        out.append(_box(0.08, 1.6, 0.08, x + nx * 0.8, y + ny * 0.8, z + 8.9, ang, (236, 236, 232)))
        out.append(_box(0.5, 0.25, 0.14, x + nx * 1.55, y + ny * 1.55, z + 8.82, ang, (210, 210, 200)))
    return out


def stall(x, y, ang, rnd):
    """étal du souk : table de marchandises colorées, bâche tendue sur deux perches"""
    z = float(H(x, y))
    ca, sa = math.cos(ang), math.sin(ang)
    tarp = rnd.choice([(196, 40, 60), (30, 90, 170), (240, 240, 236), (40, 130, 90), (230, 180, 40), (130, 50, 140)])
    goods = rnd.choice([(200, 60, 50), (60, 120, 200), (230, 200, 70), (180, 120, 70), (240, 120, 160), (90, 160, 90)])
    out = [_box(1.6, 0.9, 0.8, x, y, z + 0.4, ang, (120, 96, 70)),
           _box(1.5, 0.8, 0.25, x, y, z + 0.92, ang, goods),
           _box(2.2, 2.0, 0.05, x + (-sa) * 0.4, y + ca * 0.4, z + 2.4, ang, tarp)]
    for dx in (-1.0, 1.0):
        pp = trimesh.creation.cylinder(radius=0.04, height=2.4, sections=4)
        pp.apply_translation((x + ca * dx + (-sa) * 1.3, y + sa * dx + ca * 1.3, z + 1.2))
        out.append(color(pp, (90, 80, 70)))
    if rnd.random() < 0.5:   # vêtements suspendus
        out.append(_box(1.4, 0.1, 1.1, x + (-sa) * 1.25, y + ca * 1.25, z + 1.65, ang, rnd.choice([(220, 60, 120), (40, 160, 170), (240, 200, 60), (90, 60, 160)])))
    return out


def grande_mosquee(p, base, h, rnd):
    """Grande Mosquée de Nabeul (médina), d'après la vidéo : coupole verte en tuiles, minaret carré en brique
    à panneaux sculptés, portail en pierre sculptée, murs blancs"""
    out, tex_parts = [], []
    top = base + h
    inner = p.buffer(-3)
    c = (inner if not inner.is_empty else p).representative_point()
    r = max(3.5, min(7.0, math.sqrt(p.area) / 4.0))
    dome = trimesh.creation.icosphere(subdivisions=4, radius=r)
    v = dome.vertices
    az = np.arctan2(v[:, 1], v[:, 0])
    k = 1 + 0.03 * np.cos(az * 20) * np.clip(v[:, 2] / r, 0, 1) ** 0.5
    v[:, 0] *= k; v[:, 1] *= k; v[:, 2] = np.maximum(v[:, 2], 0) * 0.9
    dome.vertices = v
    dome.apply_translation((c.x, c.y, top + 1.8))
    drum = trimesh.creation.cylinder(radius=r * 1.05, height=1.8, sections=8); drum.apply_translation((c.x, c.y, top + 0.9))
    out += [color(drum, (246, 245, 240)), color(dome, (52, 140, 84))]
    corner = max(p.exterior.coords[:-1], key=lambda q_: math.dist(q_, (c.x, c.y)))
    mx, my = corner
    vx, vy = c.x - mx, c.y - my
    L_ = math.hypot(vx, vy) or 1
    mx, my = mx + vx / L_ * 2.8, my + vy / L_ * 2.8
    s2, z0, hf = 1.9, base + 0.4, 28.0
    fut = monument_tex("grande_mosquee_fut.jpg")
    for (sx, sy), (ex, ey) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
        A = (mx + sx * s2, my + sy * s2); B = (mx + ex * s2, my + ey * s2)
        tex_parts.append(_quad_mesh([(*A, z0), (*B, z0), (*B, z0 + hf), (*A, z0 + hf)], [(0, 0), (1, 0), (1, 1), (0, 1)], fut))
    core = trimesh.creation.box(extents=(2 * s2 - 0.05, 2 * s2 - 0.05, hf)); core.apply_translation((mx, my, z0 + hf / 2))
    out.append(color(core, (176, 112, 76)))
    zt = z0 + hf
    out.append(_box(2 * s2 + 0.5, 2 * s2 + 0.5, 0.35, mx, my, zt + 0.17, 0, (230, 222, 206)))
    for cx_ in (-1, 0, 1):
        for sx, sy in ((cx_, -1), (cx_, 1), (-1, cx_), (1, cx_)):
            out.append(_box(0.45, 0.45, 0.6, mx + sx * (s2 + 0.1), my + sy * (s2 + 0.1), zt + 0.65, 0, (230, 222, 206)))
    out.append(_box(2 * s2 * 0.6, 2 * s2 * 0.6, 3.0, mx, my, zt + 1.85, 0, (180, 116, 80)))
    for side_ in range(4):
        ar = trimesh.creation.box(extents=(0.7, 0.1, 1.5)); ar.apply_translation((0, -s2 * 0.6 - 0.02, 0))
        ar.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2 * side_, (0, 0, 1))); ar.apply_translation((mx, my, zt + 1.9))
        out.append(color(ar, (60, 46, 40)))
    roof = trimesh.creation.cone(radius=s2 * 0.75, height=2.0, sections=4)
    roof.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 4, (0, 0, 1))); roof.apply_translation((mx, my, zt + 3.35))
    rod = trimesh.creation.cylinder(radius=0.05, height=1.2, sections=6); rod.apply_translation((mx, my, zt + 5.9))
    out += [color(roof, (52, 140, 84)), color(rod, (200, 170, 60))]
    # portail en pierre sculptée sur le plus long côté
    ext = list(p.exterior.coords)
    a, e = max(zip(ext[:-1], ext[1:]), key=lambda ab: math.dist(*ab))
    Ln = math.dist(a, e); ux, uy = (e[0] - a[0]) / Ln, (e[1] - a[1]) / Ln
    nx, ny = uy, -ux
    mxp, myp = (a[0] + e[0]) / 2, (a[1] + e[1]) / 2
    if Point(mxp + nx * 0.6, myp + ny * 0.6).within(p):
        nx, ny = -nx, -ny
    ang = math.atan2(uy, ux)
    out.append(_box(3.6, 0.3, 4.6, mxp + nx * 0.1, myp + ny * 0.1, base + 0.4 + 2.3, ang, (214, 196, 160)))
    out.append(_box(1.8, 0.34, 3.0, mxp + nx * 0.12, myp + ny * 0.12, base + 0.4 + 1.5, ang, (150, 100, 56)))
    return out, tex_parts


def ruins(zone, rnd):
    """vestiges romains (Néapolis) : murets de pierre arasés à hauteurs variables, sols de mosaïque"""
    out, mosaics = [], []
    x0_, y0_, x1_, y1_ = zone.bounds
    step = 7.0
    for gx in np.arange(x0_, x1_, step):
        for gy in np.arange(y0_, y1_, step):
            cell = box(gx, gy, gx + step, gy + step)
            if not zone.contains(cell.centroid):
                continue
            for (ax, ay), (bx, by) in (((gx, gy), (gx + step, gy)), ((gx, gy), (gx, gy + step))):
                if rnd.random() < 0.55:
                    t0, t1 = sorted((rnd.uniform(0, 0.4), rnd.uniform(0.6, 1)))
                    seg = LineString([(ax + (bx - ax) * t0, ay + (by - ay) * t0), (ax + (bx - ax) * t1, ay + (by - ay) * t1)])
                    pg = seg.buffer(0.32, cap_style=2).intersection(zone)
                    if pg.geom_type == "Polygon" and pg.area > 0.3:
                        out.append(vertical(pg, rnd.uniform(0.25, 1.6), rnd.choice([(196, 176, 134), (184, 162, 120), (206, 190, 150)]), extra=0.2))
            if rnd.random() < 0.18:
                mosaics.append(cell.buffer(-0.6))
    return out, mosaics


def landmark(lm, rnd):
    """fontaine, monument/statue, tour : modèles génériques posés à la position exacte d'OpenStreetMap"""
    x, y = lm["x"], lm["y"]
    z = float(H(x, y))
    out = []
    if lm["kind"] == "fontaine":
        basin = trimesh.creation.cylinder(radius=3.0, height=0.6, sections=24); basin.apply_translation((x, y, z + 0.3))
        water = trimesh.creation.cylinder(radius=2.7, height=0.05, sections=24); water.apply_translation((x, y, z + 0.55))
        col_ = trimesh.creation.cylinder(radius=0.35, height=1.6, sections=10); col_.apply_translation((x, y, z + 1.1))
        bowl = trimesh.creation.cylinder(radius=1.0, height=0.25, sections=16); bowl.apply_translation((x, y, z + 1.9))
        out += [color(basin, (232, 226, 212)), color(water, (70, 160, 200)), color(col_, (232, 226, 212)), color(bowl, (52, 120, 170))]
        for k in range(16):           # carreaux de céramique autour du bassin
            a = 2 * math.pi * k / 16
            t_ = _box(1.1, 0.06, 0.4, x + math.cos(a) * 3.02, y + math.sin(a) * 3.02, z + 0.3, a + math.pi / 2,
                      (34, 100, 176) if k % 2 else (226, 186, 60))
            out.append(t_)
    elif lm["kind"] == "monument":
        h_ = lm.get("h") or 5.0
        out.append(_box(2.6, 2.6, 0.5, x, y, z + 0.25, 0, (210, 204, 190)))
        out.append(_box(1.6, 1.6, 1.6, x, y, z + 1.3, 0, (226, 220, 204)))
        st = trimesh.creation.cone(radius=0.6, height=max(2.0, h_ - 2.1), sections=8); st.apply_translation((x, y, z + 2.1))
        out.append(color(st, (120, 112, 100)))
    elif lm["kind"] == "arc":            # arc monumental : deux piliers et un arc en pierre claire
        for sx in (-1, 1):
            out.append(_box(1.6, 1.6, 7.0, x + sx * 3.4, y, z + 3.5, 0, (226, 214, 188)))
        for k in range(9):
            a = math.pi * k / 8
            out.append(_box(1.0, 1.6, 0.9, x - math.cos(a) * 3.4, y, z + 7.0 + math.sin(a) * 2.2, a + math.pi / 2, (226, 214, 188)))
        out.append(_box(9.0, 1.8, 0.8, x, y, z + 9.6, 0, (214, 200, 170)))
    elif lm["kind"] == "tour":
        h_ = lm.get("h") or (24.0 if lm.get("sous") == "lighthouse" else 18.0)
        sh = trimesh.creation.cylinder(radius=1.8 if lm.get("sous") != "water_tower" else 1.2, height=h_, sections=16)
        sh.apply_translation((x, y, z + h_ / 2)); out.append(color(sh, (236, 232, 222)))
        if lm.get("sous") == "water_tower":
            tk = trimesh.creation.cylinder(radius=5.0, height=5.0, sections=20); tk.apply_translation((x, y, z + h_ + 2.5))
            out.append(color(tk, (220, 214, 200)))
        else:
            tp = trimesh.creation.cone(radius=2.2, height=2.5, sections=16); tp.apply_translation((x, y, z + h_))
            out.append(color(tp, (190, 60, 50) if lm.get("sous") == "lighthouse" else (46, 120, 80)))
    return out


def _gltfpack():
    import shutil
    for c in (os.path.join(ROOT, "node_modules", ".bin", "gltfpack.cmd"), os.path.join(ROOT, "node_modules", ".bin", "gltfpack"),
              shutil.which("gltfpack")):
        if c and os.path.exists(c):
            return c
    return None


GLTFPACK = None


def finish_glb(path):
    """1) les coordonnées de façade (_fa, _fb) deviennent TEXCOORD_1/2, attributs standard conservés par les outils glTF ;
    2) si gltfpack est installé (npm install gltfpack), compression meshopt : tuiles 4 à 6 fois plus légères,
    chargement bien plus rapide (et carte en ligne bien plus petite)."""
    import struct
    global GLTFPACK
    data = open(path, "rb").read()
    jlen = struct.unpack_from("<I", data, 12)[0]
    js = json.loads(data[20:20 + jlen])
    for m in js.get("meshes", []):
        for pr in m.get("primitives", []):
            at = pr.get("attributes", {})
            if "_fa" in at:
                at["TEXCOORD_1"] = at.pop("_fa")
            if "_fb" in at:
                at["TEXCOORD_2"] = at.pop("_fb")
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    rest = data[20 + jlen:]
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(jb) + len(rest)) + struct.pack("<II", len(jb), 0x4E4F534A) + jb + rest
    open(path, "wb").write(out)
    if GLTFPACK is None:
        GLTFPACK = _gltfpack() or ""
    if GLTFPACK:
        import subprocess
        tmp = path + ".tmp.glb"
        r = subprocess.run([GLTFPACK, "-i", path, "-o", tmp, "-cc", "-kn", "-km", "-kv", "-noq"], capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
            os.replace(tmp, path)
        elif os.path.exists(tmp):
            os.remove(tmp)


def skeleton(x, y, rnd):
    """structure poteaux-poutres en béton brut abandonnée en cours de chantier (paysage typique des abords de la ville)"""
    z = float(H(x, y)); out = []
    nx_, ny_ = rnd.choice((2, 3)), rnd.choice((2, 3)); lv = rnd.choice((1, 2, 2, 3)); ang = rnd.uniform(0, math.pi)
    ca, sa = math.cos(ang), math.sin(ang)
    for i in range(nx_):
        for j in range(ny_):
            px_, py_ = (i - (nx_ - 1) / 2) * 4.0, (j - (ny_ - 1) / 2) * 4.0
            X, Y = x + px_ * ca - py_ * sa, y + px_ * sa + py_ * ca
            out.append(_box(0.3, 0.3, lv * 3.0 + 0.8, X, Y, z + (lv * 3.0 + 0.8) / 2, ang, (176, 172, 164)))
            for r_ in range(3):
                out.append(_box(0.03, 0.03, 0.9, X + 0.08 * (r_ - 1), Y, z + lv * 3.0 + 1.25, ang, (110, 70, 50)))
    for l_ in range(1, lv + 1):
        out.append(_box(4.0 * (nx_ - 1) + 0.6, 4.0 * (ny_ - 1) + 0.6, 0.22, x, y, z + l_ * 3.0, ang, (168, 164, 156)))
    if rnd.random() < 0.6:   # murs de briques rouges au rez-de-chaussée
        out.append(_box(4.0 * (nx_ - 1), 0.2, 2.8, x - sa * 2.0 * (ny_ - 1), y + ca * 2.0 * (ny_ - 1), z + 1.4, ang, (176, 92, 62)))
    return out


def street_object(o, x, y, rnd, road_dir, facade):
    """modèle simple d'un objet urbain réel (position Mapillary). road_dir : (ux, uy, distance) de la rue la plus proche."""
    z = float(H(x, y))
    ux, uy, rd = road_dir
    nx, ny = -uy, ux  # perpendiculaire à la rue
    ang = math.degrees(math.atan2(uy, ux))
    GRIS, BLANC = (120, 124, 128), (235, 235, 230)
    parts = []

    def box(ex, ey, ez, cx, cy, cz, col, rot=ang):
        b = trimesh.creation.box(extents=(ex, ey, ez))
        b.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot), (0, 0, 1)))
        b.apply_translation((cx, cy, z + cz))
        parts.append(color(b, col))

    def pole(h, r=0.07, col=GRIS, dx=0.0, dy=0.0):
        c = trimesh.creation.cylinder(radius=r, height=h, sections=6)
        c.apply_translation((x + dx, y + dy, z + h / 2))
        parts.append(color(c, col))

    # côté rue : signe du vecteur perpendiculaire qui pointe vers la chaussée
    side = 1.0
    if rd is not None and rd > 0:
        side = -1.0 if (rd < 0) else 1.0
    if o == "object--street-light":
        pole(8.5, 0.09)
        box(1.8, 0.12, 0.12, x + nx * 0.9 * side, y + ny * 0.9 * side, 8.4, GRIS, ang + 90)
        box(0.6, 0.3, 0.15, x + nx * 1.8 * side, y + ny * 1.8 * side, 8.3, (250, 245, 220), ang + 90)
    elif o == "object--support--utility-pole":
        pole(7.5, 0.13, (150, 150, 145))
        box(1.4, 0.1, 0.1, x, y, 7.1, (150, 150, 145), ang + 90)
    elif o.startswith("object--traffic-light"):
        pole(3.4, 0.07)
        box(0.3, 0.3, 0.9, x, y, 3.6, (30, 32, 34))
        for k, c in enumerate([(200, 40, 30), (230, 170, 30), (40, 170, 70)]):
            box(0.18, 0.05, 0.18, x + math.cos(math.radians(ang)) * 0.16, y + math.sin(math.radians(ang)) * 0.16, 3.85 - k * 0.26, c)
    elif o.split("--")[0] in ("regulatory", "warning", "information", "complementary"):
        pole(2.6, 0.04)
        kind = o.split("--")[0]
        if kind == "regulatory":
            d = trimesh.creation.cylinder(radius=0.32, height=0.04, sections=20)
            d.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (math.cos(math.radians(ang + 90)), math.sin(math.radians(ang + 90)), 0)))
            d.apply_translation((x, y, z + 2.5)); parts.append(color(d, (200, 30, 35)))
            box(0.46, 0.05, 0.46, x, y, 2.5, BLANC, ang + 90)  # fond blanc derrière le disque, face à la circulation
        elif kind == "warning":
            t = trimesh.creation.cylinder(radius=0.4, height=0.04, sections=3)
            t.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (math.cos(math.radians(ang + 90)), math.sin(math.radians(ang + 90)), 0)))
            t.apply_translation((x, y, z + 2.5)); parts.append(color(t, (210, 40, 35)))
        else:
            box(0.6, 0.04, 0.6, x, y, 2.45, (30, 80, 170), ang + 90)
    elif o == "object--bench":
        box(1.6, 0.45, 0.08, x, y, 0.45, (130, 95, 60)); box(1.6, 0.06, 0.4, x - nx * 0.2, y - ny * 0.2, 0.7, (130, 95, 60))
        box(0.08, 0.4, 0.45, x, y, 0.22, GRIS)
    elif o == "object--trash-can":
        c = trimesh.creation.cylinder(radius=0.3, height=0.9, sections=10); c.apply_translation((x, y, z + 0.45)); parts.append(color(c, (60, 110, 70)))
    elif o == "object--fire-hydrant":
        c = trimesh.creation.cylinder(radius=0.15, height=0.7, sections=8); c.apply_translation((x, y, z + 0.35)); parts.append(color(c, (190, 40, 35)))
    elif o == "object--support--pole":
        pole(3.0, 0.05)
    elif o == "object--sign--store" and facade is not None:
        (fx, fy), (fnx, fny), fang = facade
        zz = float(H(fx, fy))
        b = trimesh.creation.box(extents=(rnd.uniform(2.2, 4.0), 0.18, 0.75))
        b.apply_transform(trimesh.transformations.rotation_matrix(math.radians(fang), (0, 0, 1)))
        b.apply_translation((fx + fnx * 0.12, fy + fny * 0.12, zz + 3.0))
        parts.append(color(b, rnd.choice([(200, 40, 40), (30, 110, 60), (25, 80, 160), (230, 190, 40), (240, 240, 235), (40, 40, 45)])))
    elif o == "marking--discrete--crosswalk-zebra" and rd is not None:
        for k in range(-3, 4):  # bandes blanches parallèles à la rue, réparties en travers
            box(2.6, 0.5, 0.03, x + nx * k * 1.0, y + ny * k * 1.0, 0.1, (238, 238, 232))
    return parts


def build_tile(args):
    try:
        PREC[0] = 0.0
        return _build_tile(args)
    except Exception:
        PREC[0] = 0.05  # nouvel essai, géométries arrondies
        return _build_tile(args)


def _build_tile(args):
    i, j, outdir = args
    W = G["W"]
    PROPS.clear()
    rnd = random.Random(i * 100003 + j)
    x0, y0 = i * S, j * S
    T = box(x0, y0, x0 + S, y0 + S)
    TB = T.buffer(40)
    sea = W["ocean"].intersection(T.buffer(80)) if not W["ocean"].is_empty else Polygon()
    land = T.difference(sea)
    if land.area < 1:
        return None

    # --- rues
    roads, tracks, sidew, road_lines, named_lines = [], [], [], [], []
    for k in q(G["road_tree"], TB):
        g, cls, nm, unpaved = W["roads"][k]
        w = ROAD_W.get(cls, 4)
        (tracks if unpaved else roads).append(g.buffer(w / 2, cap_style=1, join_style=1))
        if cls in URBAN_ROADS and not unpaved:
            sidew.append(g.buffer(w / 2 + 1.8, cap_style=2, join_style=1))
        road_lines.append((g, cls))
        if nm:
            named_lines.append((g, nm))
    road_u = P(unary_union(roads).intersection(land)) if roads else Polygon()
    track_u = P(unary_union(tracks).intersection(land).difference(road_u)) if tracks else Polygon()
    all_roads = P(road_u.union(track_u))
    rails = [W["rails"][k].buffer(2.5) for k in q(G["rail_tree"], TB)]
    rail_u = unary_union(rails).intersection(land).difference(all_roads) if rails else Polygon()

    # --- eau et oueds secs (les ponts = les routes passent par-dessus)
    wl = [W["water_lines"][k][0].buffer(W["water_lines"][k][1] / 2) for k in q(G["wl_tree"], TB)]
    wp = [W["water_polys"][k] for k in q(G["wp_tree"], TB)]
    water_u = unary_union(wl + wp).intersection(land).difference(all_roads) if (wl or wp) else Polygon()
    dl = [W["dry_lines"][k][0].buffer(W["dry_lines"][k][1] / 2) for k in q(G["dl_tree"], TB)]
    dry_u = unary_union(dl).intersection(land).difference(all_roads).difference(water_u) if dl else Polygon()
    pools = [W["pools"][k] for k in q(G["pool_tree"], TB)]
    pool_u = unary_union(pools).intersection(land) if pools else Polygon()
    water_u, dry_u, pool_u = P(water_u), P(dry_u), P(pool_u)
    blocked = P(unary_union([all_roads, rail_u, water_u, dry_u]))

    # --- bâtiments dont le centre est dans la tuile
    blds = []
    for k in q(G["bld_tree"], T):
        b = W["buildings"][k]
        c = b["poly"].centroid
        if not (x0 <= c.x < x0 + S and y0 <= c.y < y0 + S):
            continue
        p = b["poly"].difference(all_roads.buffer(0.4)).difference(water_u).difference(dry_u.buffer(1))
        if not sea.is_empty:
            p = p.difference(sea)
        for pp in getattr(p, "geoms", [p]):
            if pp.geom_type == "Polygon" and pp.area >= 12:
                blds.append((k, pp, b))
    bld_near = unary_union([W["buildings"][k]["poly"] for k in q(G["bld_tree"], TB)]) if len(q(G["bld_tree"], TB)) else Polygon()

    # --- sols (couches disjointes, de la plus prioritaire à la moins prioritaire)
    used = blocked.union(pool_u)
    layers_poly = {}

    def take(name, geom):
        nonlocal used
        if geom is None or geom.is_empty:
            return
        g = P(P(geom).intersection(land).difference(used))
        if g.area > 0.5:
            layers_poly[name] = layers_poly[name].union(g) if name in layers_poly else g
            used = P(used.union(g))

    # corniche : promenade dallée côté mer le long des rues qui longent la plage
    corniche_lines = []
    if not sea.is_empty:
        oc = W["ocean"]
        for g, cls in road_lines:
            if cls not in URBAN_ROADS:
                continue
            gt = g.intersection(TB)
            for part in getattr(gt, "geoms", [gt]):
                if part.geom_type != "LineString" or part.length < 25:
                    continue
                mid = part.interpolate(0.5, normalized=True)
                dmer = oc.distance(mid)
                if dmer > 175:
                    continue
                # front de mer : aucun bâtiment entre la rue et la mer (la plage peut être large)
                npt = nearest_points(oc, mid)[0]
                vue = LineString([(mid.x, mid.y), npt.coords[0]])
                if not bld_near.is_empty and vue.intersects(bld_near):
                    continue
                pa_, pb_ = part.interpolate(0.4, normalized=True), part.interpolate(0.6, normalized=True)
                du = math.hypot(pb_.x - pa_.x, pb_.y - pa_.y) or 1
                dv = math.hypot(npt.x - mid.x, npt.y - mid.y) or 1
                if abs((pb_.x - pa_.x) * (npt.x - mid.x) + (pb_.y - pa_.y) * (npt.y - mid.y)) / (du * dv) > 0.6:
                    continue                      # rue qui descend vers la mer : pas une corniche
                w_ = ROAD_W.get(cls, 6)
                a_, b_ = part.interpolate(0.45, normalized=True), part.interpolate(0.55, normalized=True)
                L_ = math.hypot(b_.x - a_.x, b_.y - a_.y) or 1
                nx_, ny_ = -(b_.y - a_.y) / L_, (b_.x - a_.x) / L_
                sd = 1 if oc.distance(Point(mid.x + nx_ * 6, mid.y + ny_ * 6)) < oc.distance(Point(mid.x - nx_ * 6, mid.y - ny_ * 6)) else -1
                try:
                    inner_ = part.offset_curve(sd * (w_ / 2))
                    outer_ = part.offset_curve(sd * (w_ / 2 + 9))
                except Exception:
                    continue
                strip = part.buffer(w_ / 2 + 9, cap_style=2).difference(part.buffer(w_ / 2, cap_style=2))
                keep_ = [g2 for g2 in getattr(strip, "geoms", [strip]) if g2.geom_type == "Polygon"
                         and oc.distance(g2.representative_point()) < oc.distance(mid)]
                if keep_:
                    take("Corniche", unary_union(keep_).difference(bld_near.buffer(1) if not bld_near.is_empty else Polygon()))
                    corniche_lines.append((part, w_, sd))
    nea = Point(*NEAPOLIS).buffer(NEAPOLIS_R)
    ruin_zone = Polygon()
    if nea.intersects(T):
        big_roads = unary_union([g.buffer(ROAD_W.get(c, 4) / 2 + 2) for g, c in road_lines
                                 if c not in ("service", "footway", "path", "pedestrian", "track", "steps", "cycleway")] or [Polygon()])
        ruin_zone = P(nea.intersection(T).intersection(land).difference(big_roads)
                      .difference(bld_near.buffer(3) if not bld_near.is_empty else Polygon()))
        take("Ruines", ruin_zone)
    sw = unary_union(sidew).difference(all_roads) if sidew else Polygon()
    take("Trottoirs", sw.intersection(bld_near.buffer(30)) if not bld_near.is_empty else Polygon())
    bch = [W["beach"][k] for k in q(G["beach_tree"], TB)]
    if bch:
        take("Plage", unary_union(bch))
    elif not sea.is_empty:
        take("Plage", W["ocean"].intersection(T.buffer(120)).buffer(45).difference(bld_near.buffer(4)))
    for k in q(G["lu_tree"], TB):
        g, name = W["landuse"][k]
        take(name, g)
    for k in q(G["lc_tree"], TB):
        g, name = W["landcover"][k]
        if name == "Foret" or bld_near.is_empty or g.intersection(bld_near).area < 0.2 * max(g.area, 1):
            take(name, g.difference(bld_near.buffer(6)) if not bld_near.is_empty else g)
    rest = P(land.difference(used))

    L = {}
    # sol continu sous toutes les couches (aucune fente ne laisse voir la mer), puis les couches par-dessus
    L["Sol"] = color(nappe(P(land.difference(dry_u).difference(water_u)), -0.12), COL["Sol"])  # trou à l'emplacement de l'oued et de l'eau
    for name, g in layers_poly.items():
        L[name] = color(nappe(g, 0.05 if name != "Trottoirs" else 0.14), COL[name])
    L["Routes"] = color(nappe(road_u, 0.06), COL["Routes"])
    med = Point(*MEDINA).buffer(MEDINA_R)
    _bb = {}

    def bld_buf(d):
        """bâtiments élargis de d mètres, calculés une seule fois par tuile (avant : à chaque arbre, très lent)"""
        if d not in _bb:
            g_ = bld_near.buffer(d) if not bld_near.is_empty else Polygon()
            shapely.prepare(g_); _bb[d] = g_
        return _bb[d]
    if med.intersects(T) and not road_u.is_empty:
        L["Paves_medina"] = color(nappe(P(road_u.intersection(med)), 0.075), COL["Paves_medina"])
    L["Pistes"] = color(nappe(track_u, 0.04), COL["Pistes"])
    L["Voie_ferree"] = color(nappe(rail_u, 0.08), COL["Voie_ferree"])
    # le lit et l'eau débordent de 1,5 m sous les berges : aucune fente au bord
    L["Eau"] = color(nappe(P(water_u.buffer(1.5).intersection(land)), -0.35), COL["Eau"])
    L["Lit_oued_sec"] = color(nappe(P(dry_u.buffer(1.5).intersection(land).difference(all_roads)), -1.6), COL["Lit_oued_sec"])
    L["Piscines"] = color(nappe(pool_u, 0.1), COL["Piscines"])
    # bord de mer : eau peu profonde turquoise et ligne d'écume le long de la plage
    if not sea.is_empty:
        sea_t = P(W["ocean"].intersection(T))
        if not sea_t.is_empty:
            L["Littoral"] = color(nappe(P(sea_t.intersection(land.buffer(38)).difference(land)), -0.66), (64, 176, 182))
            L["Ecume"] = color(nappe(P(sea_t.intersection(land.buffer(3.0)).difference(land)), -0.6), (250, 250, 248))
    # berges de l'oued : petit talus vertical pour que le lit paraisse encaissé
    if not dry_u.is_empty:
        bank = dry_u.buffer(0.6).difference(dry_u).intersection(land).difference(all_roads)
        bm = [vertical(g, 0.0, COL["Lit_oued_sec"], extra=1.7) for g in getattr(bank, "geoms", [bank])
              if g.geom_type == "Polygon" and g.area > 0.3]
        L["Berges_oued"] = trimesh.util.concatenate(bm) if bm else None

    # --- bordures de trottoir peintes en rouge et blanc le long des grandes avenues (comme aux ronds-points de Nabeul)
    main_ = [g.buffer(ROAD_W.get(c, 8) / 2, cap_style=1, join_style=1) for g, c in road_lines if c in ("trunk", "primary", "secondary")]
    minor_ = [g.buffer(ROAD_W.get(c, 4) / 2 + 0.3, cap_style=1, join_style=1) for g, c in road_lines if c not in ("trunk", "primary", "secondary")]
    curbs_r, curbs_w = [], []
    if main_:
        mu = unary_union(main_)
        edge = mu.boundary
        if minor_:
            edge = edge.difference(unary_union(minor_))
        edge = edge.intersection(T).difference(bld_near.buffer(0.5) if not bld_near.is_empty else Polygon())
        for ln in getattr(edge, "geoms", [edge]):
            if ln.geom_type != "LineString" or ln.length < 2:
                continue
            n_ = int(ln.length // 1.0)
            for i_ in range(n_):
                seg = shapely.ops.substring(ln, i_ * 1.0, (i_ + 1) * 1.0)
                pg = seg.buffer(0.14, cap_style=2)
                if pg.is_empty or pg.geom_type != "Polygon":
                    continue
                (curbs_r if i_ % 2 else curbs_w).append(vertical(pg, 0.18, (200, 40, 40) if i_ % 2 else (246, 246, 242), extra=0.1))
    L["Mobilier_bordures"] = trimesh.util.concatenate(curbs_r + curbs_w) if (curbs_r or curbs_w) else None

    # --- bâtiments, portes, fenêtres, murs de villa
    road_near = all_roads.buffer(6.0) if not all_roads.is_empty else Polygon()   # pour savoir quels murs donnent sur la rue
    shapely.prepare(road_near)
    bk, be, doors, villa, foots, mos = [], [], [], [], [], []
    roofs, monuments = [], []
    for k, p, b in blds:
        xs, ys = np.array(p.exterior.coords).T
        hz = H(xs, ys)
        base = float(hz.min()) - 0.4
        h = b["h"] + float(hz.max() - hz.min()) + 0.4
        mosque = b["cls"] in ("mosque", "religious")
        wall = (250, 248, 242) if mosque else rnd.choice(WALLS)
        if b.get("reel"):
            parts_r = []
            try:
                batiment_reel(p, base, b, rnd, road_near, parts_r, roofs)
            except Exception as ex:
                print(f"\n  bâtiment réel « {b['reel'].get('nom')} » : {ex}")
            bk.extend(parts_r)
            foots.append([[round(a, 1), round(c, 1)] for a, c in p.exterior.coords[:-1]])
            continue
        try:
            fac = None if mosque else {"floors": max(1, int(round(b["h"] / STOREY))), "style": b.get("style", 0), "shop": b.get("shop", False),
                                       "brick": b.get("brick", False)}
            m = prism(p, base, h, wall, floor0=None if mosque else base + 0.4, facade=fac)
        except Exception:
            continue
        if mosque and b.get("name") == "الجامع الكبير":
            parts_, texp = grande_mosquee(p, base, h, rnd)
            mos.extend(parts_); monuments.extend(texp)
        elif mosque and "عاشور" in (b.get("name") or ""):
            parts_, texp = sidi_achour(p, base, h, rnd)
            mos.extend(parts_); monuments.extend(texp)
        elif mosque:
            mos.extend(mosque_parts(p, base, h, rnd, b))
        elif (p.area < 260 and b["h"] <= 2 * STOREY + 0.5 and rnd.random() < 0.035
              and Point(p.centroid).distance(Point(MEDINA)) > MEDINA_R):
            roofs.append(tile_roof(p, base + h))                     # rares toits de tuiles rouges (villas), vus du drone
        else:
            roofs.extend(roof_equipment(p, base + h, int(round(b["h"] / STOREY)), rnd))
        (bk if b["known"] else be).append(m)
        foots.append([[round(a, 1), round(c, 1)] for a, c in p.exterior.coords[:-1]])
        if not mosque:
            facade_fer(p, base + 0.4, int(round(b["h"] / STOREY)), b.get("shop", False), rnd, road_near)
        # façade côté rue
        c = p.centroid
        idx = G["main_road_tree"].nearest(c)
        rl = W["roads"][G["main_road_idx"][idx]][0]
        rp = nearest_points(rl, c)[0]
        if rp.distance(c) > 60:
            continue
        ext = list(p.exterior.coords)
        best = None
        for a, e in zip(ext[:-1], ext[1:]):
            Ln = math.dist(a, e)
            if Ln < 2.5:
                continue
            mid = ((a[0] + e[0]) / 2, (a[1] + e[1]) / 2)
            d = math.dist(mid, (rp.x, rp.y))
            if best is None or d < best[0]:
                best = (d, a, e, Ln, mid)
        if not best:
            continue
        _, a, e, Ln, (mx, my) = best
        ux, uy = (e[0] - a[0]) / Ln, (e[1] - a[1]) / Ln
        nx, ny = uy, -ux
        if Point(mx + nx * 0.5, my + ny * 0.5).within(p):
            nx, ny = -nx, -ny
        ang = math.degrees(math.atan2(uy, ux))
        zf = float(H(mx, my))
        # seule la porte est en volume ; les fenêtres sont dessinées par le shader du jeu (web/js/materials.js)
        for zz, hh, ww, off in [(0.0, 2.3, 1.3, 0.0)]:
            d = trimesh.creation.box(extents=(ww, 0.2, hh))
            d.apply_transform(trimesh.transformations.rotation_matrix(math.radians(ang), (0, 0, 1)))
            d.apply_translation((mx + nx * 0.06 + ux * off, my + ny * 0.06 + uy * off, zf + zz + hh / 2))
            doors.append(d)
        # villas isolées : mur de clôture blanc avec portail côté rue + un arbre dans le jardin
        A = p.area
        if 50 < A < 450:
            near = [W["buildings"][n]["poly"] for n in q(G["bld_tree"], p.buffer(7)) if n != k]
            if not any(o.distance(p) < 5 for o in near):
                ring = p.buffer(5.0, join_style=2).difference(p.buffer(4.4, join_style=2))
                gate = affinity.translate(affinity.rotate(box(-1.8, -6, 1.8, 6), ang, origin=(0, 0)), mx, my)
                cut = ring.difference(gate).difference(all_roads.buffer(0.3)).difference(water_u).difference(dry_u)
                for o in near:
                    cut = cut.difference(o.buffer(1.2))
                for g in getattr(cut, "geoms", [cut]):
                    if g.geom_type == "Polygon" and g.area > 0.8 and len(g.interiors) == 0:
                        villa.append(vertical(g, 2.3, COL["Murs"]))
                        ext_ = g.exterior
                        for d0 in np.arange(0, ext_.length, 3.2):
                            pp = ext_.interpolate(d0)
                            if p.buffer(4.6, join_style=2).exterior.distance(pp) < 0.4:   # côté extérieur seulement
                                villa.append(_box(0.5, 0.5, 2.75, pp.x, pp.y, float(H(pp.x, pp.y)) + 1.37, math.radians(ang), (246, 246, 242)))
                        foots.append([[round(a, 1), round(c, 1)] for a, c in g.exterior.coords[:-1]])
                if rnd.random() < 0.5:
                    tx, ty = mx + nx * 2.6 + rnd.uniform(-2, 2), my + ny * 2.6 + rnd.uniform(-2, 2)
                    if not all_roads.contains(Point(tx, ty)) and not p.buffer(0.8).contains(Point(tx, ty)):
                        villa += tree_mesh(rnd, tx, ty, rnd.choice(["palm", "palm", "washingtonia", "tree", "tree", "cypress", "phoenix"]))
                        if rnd.random() < 0.35:                  # un deuxième palmier dans le jardin
                            tx2, ty2 = mx - nx * 2.4 + rnd.uniform(-2, 2), my - ny * 2.4 + rnd.uniform(-2, 2)
                            if not all_roads.contains(Point(tx2, ty2)) and not p.buffer(0.8).contains(Point(tx2, ty2)):
                                villa += tree_mesh(rnd, tx2, ty2, rnd.choice(["palm", "washingtonia"]))
    L["Batiments_hauteur_connue"] = trimesh.util.concatenate(bk) if bk else None
    L["Batiments_hauteur_estimee"] = trimesh.util.concatenate(be) if be else None
    L["Portes_fenetres_bleues"] = color(trimesh.util.concatenate(doors), COL["Portes_fenetres_bleues"]) if doors else None
    L["Villas_murs_jardins"] = trimesh.util.concatenate(villa) if villa else None
    for lm in W.get("landmarks", []):
        if x0 <= lm["x"] < x0 + S and y0 <= lm["y"] < y0 + S:
            mos.extend(landmark(lm, rnd))
            foots.append([[round(lm["x"] + 2.5 * math.cos(t), 1), round(lm["y"] + 2.5 * math.sin(t), 1)] for t in np.linspace(0, 2 * math.pi, 10, endpoint=False)])
    for key, mx_, my_, m_ in W.get("monuments", []):
        if x0 <= mx_ < x0 + S and y0 <= my_ < y0 + S and key == "jarre":
            mos.extend(jarre(mx_, my_, float(m_.get("hauteur_m", 9))))
            foots.append([[round(mx_ + 3.3 * math.cos(t), 1), round(my_ + 3.3 * math.sin(t), 1)] for t in np.linspace(0, 2 * math.pi, 12, endpoint=False)])
    L["Mosquees"] = trimesh.util.concatenate(mos) if mos else None
    L["Equipements_toits"] = trimesh.util.concatenate(roofs) if roofs else None
    for n_, m_ in enumerate(monuments):
        L[f"Monument_{n_}"] = m_

    # --- murs et clôtures réels (Overture)
    wm = []
    for k in q(G["wall_tree"], TB):
        g, kind = W["walls"][k]
        g = g.intersection(T)
        if g.is_empty:
            continue
        poly = g.buffer(0.25 if kind == "wall" else 0.08, cap_style=2).difference(all_roads)
        for pp in getattr(poly, "geoms", [poly]):
            if pp.geom_type == "Polygon" and pp.area > 0.2:
                wm.append(vertical(pp, 2.2 if kind == "wall" else 1.6, COL["Murs"] if kind == "wall" else COL["Clotures"]))
                foots.append([[round(a, 1), round(c, 1)] for a, c in pp.exterior.coords[:-1]])
    L["Murs_reels"] = trimesh.util.concatenate(wm) if wm else None

    # --- mobilier urbain réel (Mapillary)
    furn = []
    for x, y, o in W["street"]:
        if not (x0 <= x < x0 + S and y0 <= y < y0 + S):
            continue
        p = Point(x, y)
        rl = W["roads"][G["main_road_idx"][G["main_road_tree"].nearest(p)]][0]
        d0 = rl.project(p)
        a_, b_ = rl.interpolate(max(0, d0 - 1)), rl.interpolate(min(rl.length, d0 + 1))
        L_ = math.hypot(b_.x - a_.x, b_.y - a_.y) or 1
        ux, uy = (b_.x - a_.x) / L_, (b_.y - a_.y) / L_
        rp = rl.interpolate(d0)
        if o.startswith("marking--"):
            x, y = rp.x, rp.y  # le marquage est sur la chaussée
        side = (-(uy) * (rp.x - x) + ux * (rp.y - y))  # >0 si la rue est à gauche de l'objet
        facade = None
        if o == "object--sign--store":
            near = [k for k in q(G["bld_tree"], p.buffer(15))]
            if near:
                bp = min((W["buildings"][k]["poly"] for k in near), key=lambda g: g.distance(p))
                ext = list(bp.exterior.coords)
                best = min(zip(ext[:-1], ext[1:]), key=lambda ab: LineString(ab).distance(p))
                (ax, ay), (bx, by) = best
                Lb = math.dist(best[0], best[1]) or 1
                fux, fuy = (bx - ax) / Lb, (by - ay) / Lb
                fp = LineString(best).interpolate(LineString(best).project(p))
                fnx, fny = fuy, -fux
                if Point(fp.x + fnx * 0.5, fp.y + fny * 0.5).within(bp):
                    fnx, fny = -fnx, -fny
                facade = ((fp.x, fp.y), (fnx, fny), math.degrees(math.atan2(fuy, fux)))
        furn += street_object(o, x, y, rnd, (ux, uy, 1.0 if side >= 0 else -1.0), facade)
    L["Mobilier_urbain"] = trimesh.util.concatenate(furn) if furn else None

    # --- végétation : palmiers des avenues, parcs, forêts, garrigue, vergers (oliviers)
    veg = []
    for g_ in (land, all_roads, water_u, dry_u):          # tests « point dedans » beaucoup plus rapides
        if g_ is not None and not g_.is_empty:
            shapely.prepare(g_)
    for g, cls in road_lines:
        if cls in ("primary", "secondary", "trunk"):
            g2 = g.intersection(T)
            for part in getattr(g2, "geoms", [g2]):
                if part.geom_type != "LineString":
                    continue
                # palmiers seulement sur un vrai terre-plein central : entre deux chaussées parallèles (avenue à double sens)
                others = [o for o, c2 in road_lines if c2 == cls and o is not g]
                for dd in np.arange(11, part.length, 22):
                    pt = part.interpolate(dd)
                    best = None
                    for o in others:
                        d_ = o.distance(pt)
                        if 6 < d_ < 30 and (best is None or d_ < best[0]):
                            best = (d_, o)
                    if not best:
                        continue
                    q_ = best[1].interpolate(best[1].project(pt))
                    mid = Point((pt.x + q_.x) / 2, (pt.y + q_.y) / 2)
                    if land.contains(mid) and not all_roads.contains(mid) and not bld_buf(1).contains(mid) \
                            and not water_u.contains(mid):
                        rr_ = rnd.random()
                        veg += tree_mesh(rnd, mid.x, mid.y, "araucaria" if rr_ < 0.12 else "washingtonia" if rr_ < 0.5 else "palm")

        if cls in ("primary", "secondary", "trunk", "tertiary"):                 # ficus taillés en voûte continue, troncs chaulés
            g2 = g.intersection(T)
            spacing = 7.0 if cls != "tertiary" else 10.0
            for part in getattr(g2, "geoms", [g2]):
                if part.geom_type != "LineString" or part.length < 20:
                    continue
                for dd in np.arange(4, part.length - 2, spacing):
                    if cls == "tertiary" and rnd.random() > 0.6:
                        continue
                    pa, pb = part.interpolate(max(0, dd - 1)), part.interpolate(min(part.length, dd + 1))
                    L_ = math.hypot(pb.x - pa.x, pb.y - pa.y) or 1
                    for sd in (-1, 1):
                        off = sd * (ROAD_W.get(cls, 6) / 2 + 1.3)
                        pt = Point((pa.x + pb.x) / 2 - (pb.y - pa.y) / L_ * off, (pa.y + pb.y) / 2 + (pb.x - pa.x) / L_ * off)
                        if land.contains(pt) and not bld_buf(1.8).contains(pt) and not all_roads.contains(pt) \
                                and not water_u.contains(pt) and not dry_u.contains(pt) and Point(*NEAPOLIS).distance(pt) > NEAPOLIS_R:
                            # grands axes : quelques Washingtonia entre les ficus (avenues et entrées de ville)
                            pw_ = {"trunk": 0.3, "primary": 0.25, "secondary": 0.12}.get(cls, 0.0)
                            veg += tree_mesh(rnd, pt.x, pt.y, "washingtonia" if rnd.random() < pw_ else "ficus")
        if cls in ("residential",):                                              # ficus d'alignement, au bord du trottoir
            g2 = g.intersection(T)
            for part in getattr(g2, "geoms", [g2]):
                if part.geom_type != "LineString" or part.length < 30:
                    continue
                for dd in np.arange(13, part.length - 5, 27):
                    if rnd.random() > 0.35:
                        continue
                    pa, pb = part.interpolate(dd - 1), part.interpolate(dd + 1)
                    L_ = math.hypot(pb.x - pa.x, pb.y - pa.y) or 1
                    sd = rnd.choice((-1, 1)) * (ROAD_W.get(cls, 6) / 2 + 1.2)
                    pt = Point((pa.x + pb.x) / 2 - (pb.y - pa.y) / L_ * sd, (pa.y + pb.y) / 2 + (pb.x - pa.x) / L_ * sd)
                    if land.contains(pt) and not bld_buf(1.5).contains(pt) and not all_roads.contains(pt) \
                            and not water_u.contains(pt) and not dry_u.contains(pt):
                        veg += tree_mesh(rnd, pt.x, pt.y, "street_tree")

    def scatter(geom, per_m2, cap, kind):
        n = min(cap, int(geom.area * per_m2))
        if n <= 0:
            return
        bx0, by0, bx1, by1 = geom.bounds
        pts = shapely.points(np.column_stack([np.random.default_rng(rnd.randrange(1 << 30)).uniform(bx0, bx1, n * 3),
                                              np.random.default_rng(rnd.randrange(1 << 30)).uniform(by0, by1, n * 3)]))
        inside = [pt for pt in pts if geom.contains(pt)][:n]
        for pt in inside:
            veg.extend(tree_mesh(rnd, pt.x, pt.y, kind))

    if "Parcs" in layers_poly:
        scatter(layers_poly["Parcs"], 1 / 250, 120, "tree")
        scatter(layers_poly["Parcs"], 1 / 2500, 12, "araucaria")
    if not dry_u.is_empty:  # touffes et lauriers-roses dans le lit sec
        scatter(dry_u.buffer(-3), 1 / 180, 150, "bush_lit")
    if "Foret" in layers_poly:
        scatter(layers_poly["Foret"], 1 / 110, 450, "tree")
    if "Garrigue" in layers_poly:
        scatter(layers_poly["Garrigue"], 1 / 350, 200, "bush")
    if "Vergers" in layers_poly:
        scatter(layers_poly["Vergers"], 1 / 64, 600, "olive")
    if "Cultures" in layers_poly:          # oliviers épars au bord des champs (vidéo S17)
        scatter(layers_poly["Cultures"], 1 / 900, 80, "olive")
    if "Parcs" in layers_poly:
        scatter(layers_poly["Parcs"], 1 / 1500, 20, "cypress")
        scatter(layers_poly["Parcs"], 1 / 420, 40, "palm")
        scatter(layers_poly["Parcs"], 1 / 900, 20, "phoenix")
        scatter(layers_poly["Parcs"], 1 / 900, 20, "washingtonia")
    # grands eucalyptus sur les berges de l'oued et les terrains vagues voisins (vus depuis les toits de Bir Chellouf)
    try:
        if not dry_u.is_empty:
            berges = dry_u.buffer(28).difference(dry_u.buffer(3)).intersection(land).difference(bld_buf(3)).difference(all_roads.buffer(2))
            scatter(P(berges), 1 / 700, 25, "eucalyptus")
    except Exception:
        pass
    # ronds-points : un grand Phoenix au centre, une couronne de palmiers sur les plus grands
    for cx_, cy_, rr in W.get("ronds_points", []):
        if not (x0 <= cx_ < x0 + S and y0 <= cy_ < y0 + S) or rr < 3.5:
            continue
        if not all_roads.contains(Point(cx_, cy_)):
            veg += tree_mesh(rnd, cx_, cy_, "phoenix" if rr < 14 else "washingtonia")
        if rr >= 8:
            nring = int(min(14, max(4, rr * 0.7)))
            a0 = rnd.uniform(0, 6.28)
            for k in range(nring):
                a_ = a0 + 2 * math.pi * k / nring
                px_, py_ = cx_ + math.cos(a_) * (rr - 3.5), cy_ + math.sin(a_) * (rr - 3.5)
                if not all_roads.contains(Point(px_, py_)):
                    veg += tree_mesh(rnd, px_, py_, "palm" if k % 2 else "washingtonia")
    # hôtels et résidences (Hammamet, Nabeul plage) : jardins plantés de palmiers
    for pl in W.get("places", []):
        if pl.get("categorie") not in ("hotel", "resort", "beach_resort") or not (x0 <= pl["x"] < x0 + S and y0 <= pl["y"] < y0 + S):
            continue
        for k in range(rnd.randint(8, 18)):
            a_, d_ = rnd.uniform(0, 6.28), rnd.uniform(12, 55)
            pt = Point(pl["x"] + math.cos(a_) * d_, pl["y"] + math.sin(a_) * d_)
            if land.contains(pt) and not all_roads.contains(pt) and not bld_buf(2).contains(pt) and not water_u.contains(pt):
                veg += tree_mesh(rnd, pt.x, pt.y, rnd.choice(["washingtonia", "washingtonia", "palm", "phoenix"]))
    # cours et jardins privés : sur le satellite, des palmiers dépassent partout des murs ; on en sème dans les
    # espaces libres entre les maisons (ni rue, ni toit, ni eau), hors médina et hors champs
    try:
        free_ = land.difference(bld_near.buffer(2.2)).difference(all_roads.buffer(2.5)).difference(water_u).difference(dry_u)
        free_ = free_.difference(med) if not med.is_empty else free_
        for k_ in ("Vergers", "Cultures", "Foret", "Garrigue", "Plage"):
            if k_ in layers_poly:
                free_ = free_.difference(layers_poly[k_])
        dense = bld_near.buffer(25).intersection(free_)          # seulement en ville (près des maisons)
        scatter(P(dense), 1 / 1200, 90, "palm")
        scatter(P(dense), 1 / 6000, 18, "washingtonia")
    except Exception:
        pass
    # squelettes de béton inachevés sur les terrains vagues (vidéo S15)
    for key_ in ("Prairie",):
        for pg in getattr(layers_poly.get(key_, Polygon()), "geoms", [layers_poly.get(key_, Polygon())]):
            if pg.geom_type == "Polygon" and pg.area > 500 and rnd.random() < 0.18:
                c_ = pg.buffer(-6).representative_point() if not pg.buffer(-6).is_empty else None
                if c_ is not None and pg.contains(c_):
                    veg.extend(skeleton(c_.x, c_.y, rnd))
    L["Vegetation"] = trimesh.util.concatenate(veg) if veg else None

    # --- corniche : muret blanc coiffé de carreaux verts côté mer, plots rouges et blancs côté route, grands lampadaires
    cor = []
    for part, w_, sd in corniche_lines:
        try:
            outer_ = part.offset_curve(sd * (w_ / 2 + 8.6)).intersection(T)
            edge_ = part.offset_curve(sd * (w_ / 2 + 0.5)).intersection(T)
        except Exception:
            continue
        for ln in getattr(outer_, "geoms", [outer_]):
            if ln.geom_type != "LineString":
                continue
            for d0 in np.arange(0, ln.length - 0.5, 3.0):
                seg = shapely.ops.substring(ln, d0, min(ln.length, d0 + 3.0))
                pg = seg.buffer(0.28, cap_style=2)
                if pg.geom_type != "Polygon" or bld_near.contains(pg.centroid) or not land.contains(pg.centroid):
                    continue
                cor.append(vertical(pg, 0.62, (246, 246, 242), extra=0.2))
                zt = float(np.max(H(*[np.array(v) for v in pg.exterior.coords.xy]))) + 0.62
                cap = trimesh.creation.extrude_polygon(seg.buffer(0.36, cap_style=2), 0.12)
                cap.apply_translation((0, 0, zt))
                cor.append(color(cap, (40, 150, 120)))
        for ln in getattr(edge_, "geoms", [edge_]):
            if ln.geom_type != "LineString":
                continue
            for n_, d0 in enumerate(np.arange(1.0, ln.length, 2.6)):
                pt = ln.interpolate(d0)
                if all_roads.contains(pt) and road_u.distance(pt) == 0 and not land.contains(pt):
                    continue
                zz = float(H(pt.x, pt.y))
                pl = trimesh.creation.cone(radius=0.16, height=0.5, sections=8); pl.apply_translation((pt.x, pt.y, zz + 0.05))
                cor.append(color(pl, (210, 40, 40) if n_ % 2 else (246, 246, 242)))
            for d0 in np.arange(12.0, ln.length, 30.0):
                pa, pb = ln.interpolate(max(0, d0 - 1)), ln.interpolate(min(ln.length, d0 + 1))
                cor.extend(lamp_double(ln.interpolate(d0).x, ln.interpolate(d0).y, math.atan2(pb.y - pa.y, pb.x - pa.x)))
        try:
            rows = [part.offset_curve(sd * (w_ / 2 + o_)).intersection(T) for o_ in (2.6, 6.4)]
        except Exception:
            rows = []
        for r_i, row in enumerate(rows):
            for ln in getattr(row, "geoms", [row]):
                if ln.geom_type != "LineString":
                    continue
                for n_, d0 in enumerate(np.arange(4.5 + r_i * 4.5, ln.length, 9.0)):
                    pt = ln.interpolate(d0)
                    if not land.contains(pt) or bld_near.contains(pt):
                        continue
                    tree_mesh(rnd, pt.x, pt.y, "palm")
                    zz = float(H(pt.x, pt.y))
                    if r_i == 0 and n_ % 2 == 1:             # bac à plantes carré + arbuste
                        cor.append(_box(1.3, 1.3, 0.55, pt.x, pt.y, zz + 0.27, 0, (226, 214, 196)))
                        cor.append(_box(1.1, 1.1, 0.1, pt.x, pt.y, zz + 0.56, 0, (110, 84, 60)))
                    if r_i == 1 and n_ % 2 == 0:             # banc
                        pa, pb = ln.interpolate(max(0, d0 - 1)), ln.interpolate(min(ln.length, d0 + 1))
                        a_ = math.atan2(pb.y - pa.y, pb.x - pa.x)
                        bx_, by_ = pt.x + math.cos(a_) * 2.5, pt.y + math.sin(a_) * 2.5
                        cor.append(_box(1.8, 0.5, 0.45, bx_, by_, float(H(bx_, by_)) + 0.22, a_, (232, 228, 220)))
    L["Mobilier_corniche"] = trimesh.util.concatenate(cor) if cor else None

    # --- souk : étals et bâches le long des rues de la médina
    souk = []
    if med.intersects(T):
        for g, cls in road_lines:
            gt = g.intersection(med).intersection(T)
            for part in getattr(gt, "geoms", [gt]):
                if part.geom_type != "LineString" or part.length < 8:
                    continue
                w_ = ROAD_W.get(cls, 5)
                for d0 in np.arange(2.0, part.length - 2, 3.4):
                    if rnd.random() > 0.55:
                        continue
                    pa, pb = part.interpolate(d0 - 0.5), part.interpolate(d0 + 0.5)
                    L_ = math.hypot(pb.x - pa.x, pb.y - pa.y) or 1
                    ang = math.atan2(pb.y - pa.y, pb.x - pa.x)
                    for sd in (-1, 1):
                        nx_, ny_ = -(pb.y - pa.y) / L_ * sd, (pb.x - pa.x) / L_ * sd
                        cx_, cy_ = (pa.x + pb.x) / 2 + nx_ * (w_ / 2 + 0.2), (pa.y + pb.y) / 2 + ny_ * (w_ / 2 + 0.2)
                        if bld_near.contains(Point(cx_, cy_)):
                            cx_, cy_ = cx_ - nx_ * 1.2, cy_ - ny_ * 1.2
                        souk.extend(stall(cx_, cy_, ang + (math.pi if sd < 0 else 0), rnd))
    L["Mobilier_souk"] = trimesh.util.concatenate(souk) if souk else None

    # --- voitures garées le long des rues (beaucoup de taxis jaunes)
    cars = []
    for g, cls in road_lines:
        if cls not in ("primary", "secondary", "tertiary", "residential", "unclassified", "trunk"):
            continue
        gt = g.intersection(T)
        w_ = ROAD_W.get(cls, 5)
        for part in getattr(gt, "geoms", [gt]):
            if part.geom_type != "LineString" or part.length < 14:
                continue
            for d0 in np.arange(6.0, part.length - 6, 6.2):
                if rnd.random() > (0.24 if cls != "residential" else 0.14):   # rues dégagées pour rouler
                    continue
                pa, pb = part.interpolate(d0 - 0.5), part.interpolate(d0 + 0.5)
                L_ = math.hypot(pb.x - pa.x, pb.y - pa.y) or 1
                sd = rnd.choice((-1, 1))
                nx_, ny_ = -(pb.y - pa.y) / L_ * sd, (pb.x - pa.x) / L_ * sd
                off = w_ / 2 - 1.05
                cx_, cy_ = (pa.x + pb.x) / 2 + nx_ * off, (pa.y + pb.y) / 2 + ny_ * off
                pt = Point(cx_, cy_)
                if med.contains(pt) or bld_buf(0.5).contains(pt) or not road_u.contains(pt):
                    continue
                cars.extend(car(cx_, cy_, math.atan2(pb.y - pa.y, pb.x - pa.x), rnd))
    L["Voitures"] = trimesh.util.concatenate(cars) if cars else None
    for g, cls in road_lines:
        if cls not in ("trunk", "primary"):
            continue
        gt = g.intersection(T)
        for part in getattr(gt, "geoms", [gt]):
            if part.geom_type != "LineString" or part.length < 30:
                continue
            for d0 in [part.length / 2]:
                if rnd.random() > part.length / 450:      # environ un panneau tous les 450 m de grand axe
                    continue
                pa, pb = part.interpolate(d0 - 1), part.interpolate(d0 + 1)
                L_ = math.hypot(pb.x - pa.x, pb.y - pa.y) or 1
                sd = rnd.choice((-1, 1))
                px_, py_ = (pa.x + pb.x) / 2 - (pb.y - pa.y) / L_ * sd * (ROAD_W.get(cls, 10) / 2 + 3.5), (pa.y + pb.y) / 2 + (pb.x - pa.x) / L_ * sd * (ROAD_W.get(cls, 10) / 2 + 3.5)
                pt = Point(px_, py_)
                if land.contains(pt) and not bld_buf(2).contains(pt) and not all_roads.contains(pt) and not med.contains(pt):
                    prop("panneau", px_, py_, float(H(px_, py_)), math.atan2(pb.y - pa.y, pb.x - pa.x) + math.pi / 2 * (1 if sd > 0 else -1), rnd.randrange(4))

    # --- sites archéologiques cartographiés dans OpenStreetMap (forme exacte)
    for rz in W.get("ruines_osm", []):
        if rz.intersects(T):
            z_ = P(rz.intersection(T).difference(bld_near.buffer(2) if not bld_near.is_empty else Polygon()))
            if not z_.is_empty and z_.area > 100:
                ruin_zone = P(unary_union([ruin_zone, z_]))
    # --- lignes électriques (OpenStreetMap) : pylônes en treillis tous les ~220 m et câbles
    wires = []
    for ln_ in W.get("power", []):
        if not ln_.intersects(TB):
            continue
        n_ = max(1, int(ln_.length // 220))
        pts_ = [ln_.interpolate(k / n_, normalized=True) for k in range(n_ + 1)]
        for k, pt in enumerate(pts_):
            if T.contains(pt):
                a_ = pts_[min(k + 1, n_)] if k < n_ else pts_[k - 1]
                prop("pylone", pt.x, pt.y, float(H(pt.x, pt.y)), math.atan2(a_.y - pt.y, a_.x - pt.x), 0)
        for k in range(n_):
            A, B = pts_[k], pts_[k + 1]
            if not (T.contains(A) or T.contains(B)):
                continue
            ang = math.atan2(B.y - A.y, B.x - A.x)
            for off in (-4.2, 0, 4.2):
                ox, oy = -math.sin(ang) * off, math.cos(ang) * off
                za, zb = float(H(A.x, A.y)) + 24, float(H(B.x, B.y)) + 24
                for t0, t1 in ((0, 0.5), (0.5, 1)):          # câble en deux segments : léger affaissement au milieu
                    sag = lambda t: -3.0 * 4 * t * (1 - t)
                    p0 = (A.x + (B.x - A.x) * t0 + ox, A.y + (B.y - A.y) * t0 + oy, za + (zb - za) * t0 + sag(t0))
                    p1 = (A.x + (B.x - A.x) * t1 + ox, A.y + (B.y - A.y) * t1 + oy, za + (zb - za) * t1 + sag(t1))
                    wires.append(color(trimesh.creation.cylinder(radius=0.04, segment=[p0, p1], sections=3), (60, 60, 60)))
    L["Mobilier_cables"] = trimesh.util.concatenate(wires) if wires else None

    # --- vestiges de Néapolis
    if not ruin_zone.is_empty:
        rw, mosa = ruins(ruin_zone, rnd)
        L["Ruines_murets"] = trimesh.util.concatenate(rw) if rw else None
        if mosa:
            L["Ruines_mosaiques"] = color(nappe(P(unary_union(mosa).intersection(ruin_zone)), 0.09), (176, 112, 84))
        # entrée du site : pavillon blanc à porche
        ent = nearest_points(ruin_zone.boundary, all_roads)[0] if not all_roads.is_empty else ruin_zone.representative_point()
        if T.contains(ent):
            zz = float(H(ent.x, ent.y))
            L["Neapolis_entree"] = trimesh.util.concatenate([
                _box(9, 5, 4.2, ent.x, ent.y, zz + 2.1, 0, (246, 245, 240)),
                _box(3.2, 5.3, 3.0, ent.x, ent.y, zz + 1.5, 0, (60, 56, 52)),
                _box(9.4, 5.4, 0.4, ent.x, ent.y, zz + 4.4, 0, (226, 222, 210)),
                color(trimesh.creation.cylinder(radius=0.05, height=7, sections=6).apply_translation((ent.x + 5.5, ent.y, zz + 3.5)), (200, 200, 200)),
                _box(0.04, 1.6, 1.0, ent.x + 5.5, ent.y + 0.8, zz + 6.4, 0, (210, 30, 40))])
            foots.append([[round(ent.x + dx, 1), round(ent.y + dy, 1)] for dx, dy in ((-4.5, -2.5), (4.5, -2.5), (4.5, 2.5), (-4.5, 2.5))])

    # --- export glb
    scene = trimesh.Scene()
    Z2Y = trimesh.transformations.rotation_matrix(-math.pi / 2, (1, 0, 0))
    nfaces = 0
    for name, m in L.items():
        if m is None or not len(m.faces):
            continue
        m.apply_transform(Z2Y)
        scene.add_geometry(m, node_name=name, geom_name=name)
        nfaces += len(m.faces)
    tid = f"t_{i}_{j}"
    gpath = os.path.join(outdir, "tiles", tid + ".glb")
    scene.export(gpath, file_type="glb", include_normals=True)
    finish_glb(gpath)
    # relief local de la tuile (51 x 51 points, pas de 10 m) pour poser le personnage
    gxs = x0 + np.arange(0, S + 0.1, GRID)
    gys = y0 + np.arange(0, S + 0.1, GRID)
    GX, GY = np.meshgrid(gxs, gys)
    hm = np.round(H(GX, GY) * 10).astype(int)
    props_ = {k: [v for v in vs if x0 <= v[0] < x0 + S and y0 <= v[1] < y0 + S] for k, vs in PROPS.items()}
    # sécurité : aucun arbre ni lampadaire sur la chaussée
    if not road_u.is_empty:
        for k in ("eucalyptus", "palm", "washingtonia", "phoenix", "ficus", "tree", "bush", "araucaria", "lamp2", "olive", "cypress", "panneau"):
            if props_.get(k):
                xy_ = np.array([v[:2] for v in props_[k]])
                ok_ = ~shapely.contains_xy(road_u, xy_[:, 0], xy_[:, 1])
                props_[k] = [v for v, o in zip(props_[k], ok_) if o]
    # voies pour la circulation (voitures qui roulent, passants) : axes des rues, simplifiés
    voies = []
    for g, cls in road_lines:
        if cls not in ("primary", "secondary", "tertiary", "residential", "trunk", "unclassified"):
            continue
        gt = g.intersection(T)
        for part in getattr(gt, "geoms", [gt]):
            if part.geom_type == "LineString" and part.length > 25:
                voies.append([ROAD_W.get(cls, 5), [[round(x_, 1), round(y_, 1)] for x_, y_ in part.simplify(1.0).coords]])
    json.dump({"id": tid, "x0": x0, "y0": y0, "taille": S, "pas_relief": GRID, "n": len(gxs),
               "relief_dm": hm.ravel().tolist(), "collisions": foots, "objets": props_, "voies": voies,
               "rues": [[nm_, [[round(x_, 1), round(y_, 1)] for x_, y_ in pt_.simplify(2.0).coords]]
                        for g_, nm_ in named_lines for pt_ in getattr(g_.intersection(T), "geoms", [g_.intersection(T)])
                        if pt_.geom_type == "LineString" and pt_.length > 3]},
              open(os.path.join(outdir, "tiles", tid + ".json"), "w"), separators=(",", ":"))
    return {"id": tid, "i": i, "j": j, "faces": nfaces, "batiments": len(blds),
            "ko": round(os.path.getsize(os.path.join(outdir, "tiles", tid + ".glb")) / 1024)}


# ============================================================ mini-carte
def minimap(W, path, ext, mpp):
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = ext
    w, h = int((x1 - x0) / mpp), int((y1 - y0) / mpp)
    im = Image.new("RGB", (w, h), (214, 198, 166))
    d = ImageDraw.Draw(im)
    P = lambda c: [((x - x0) / mpp, (y1 - y) / mpp) for x, y in c]

    def poly(g, fill):
        for p in getattr(g, "geoms", [g]):
            if p.geom_type == "Polygon" and not p.is_empty:
                d.polygon(P(p.exterior.coords), fill=fill)
                for r in p.interiors:
                    d.polygon(P(r.coords), fill=(214, 198, 166))

    for g, name in W["landcover"]:
        poly(g, COL[name])
    # en ville, la teinte urbaine recouvre la végétation (comme dans la 3D)
    urban = unary_union([b["poly"].centroid.buffer(28) for b in W["buildings"]]).simplify(4)
    poly(urban, COL["Sol"])
    for g, name in W["landuse"]:
        poly(g, COL[name])
    poly(W["ocean"], (40, 120, 170))
    for g, wdt in W["dry_lines"]:
        for p in getattr(g, "geoms", [g]):
            d.line(P(p.coords), fill=COL["Lit_oued_sec"], width=max(1, int(wdt / mpp)))
    for g, wdt in W["water_lines"]:
        for p in getattr(g, "geoms", [g]):
            d.line(P(p.coords), fill=COL["Eau"], width=max(1, int(wdt / mpp)))
    for g in W["water_polys"]:
        poly(g, COL["Eau"])
    for g, cls, nm, unp in sorted(W["roads"], key=lambda r: ROAD_W.get(r[1], 4)):
        if cls in ("footway", "path", "steps"):
            continue
        d.line(P(g.coords), fill=(176, 150, 112) if unp else ((60, 60, 64) if cls in ("primary", "trunk", "secondary") else (110, 110, 114)),
               width=max(1, int(ROAD_W.get(cls, 4) / mpp)))
    for b in W["buildings"]:
        d.polygon(P(b["poly"].exterior.coords), fill=(246, 244, 238), outline=(170, 160, 140))
    im.save(path, quality=85)


# ============================================================ principal
def rues_index(W):
    """une entrée par nom de rue : le milieu de son plus long tronçon (pour la recherche d'adresse dans le jeu)"""
    best = {}
    for g, cls, nm, unp in W["roads"]:
        if nm and (nm not in best or g.length > best[nm].length):
            best[nm] = g
    return [[nm, round(g.interpolate(0.5, normalized=True).x, 1), round(g.interpolate(0.5, normalized=True).y, 1)]
            for nm, g in sorted(best.items())]


class Suivi:
    """affichage de l'avancement : temps écoulé, tuiles par minute, temps restant, heure de fin estimée.
    Un signe de vie s'affiche toutes les 20 s même quand rien ne bouge (chargement, première tuile),
    et l'état est aussi écrit dans web/world/<zone>/progression.txt (lisible depuis une autre fenêtre)."""

    def __init__(self, fichier):
        import threading
        self.t0 = time.time(); self.etape = "démarrage"; self.n = 0; self.N = 0; self.t_tuiles = None
        self.fichier = fichier; self.last = time.time(); self.fin = False
        threading.Thread(target=self._veille, daemon=True).start()

    def hms(self, sec):
        sec = int(sec); return f"{sec // 3600}h{sec % 3600 // 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"

    def ligne(self):
        el = time.time() - self.t0
        if self.N and self.t_tuiles is not None:
            dt = time.time() - self.t_tuiles
            txt = f"[{self.hms(el)}] tuiles {self.n}/{self.N} ({100 * self.n // max(1, self.N)} %)"
            if self.n:
                rate = self.n / max(dt, 1e-6)
                reste = (self.N - self.n) / rate
                txt += f" · {rate * 60:.1f}/min · reste ≈ {self.hms(reste)} · fin vers {time.strftime('%H:%M', time.localtime(time.time() + reste))}"
            else:
                txt += f" · première tuile en cours ({self.hms(dt)})"
            return txt
        return f"[{self.hms(el)}] {self.etape} …"

    def etape_(self, nom):
        self.etape = nom; self.ecrire(); print(f"[{self.hms(time.time() - self.t0)}] {nom}", flush=True)

    def tuile(self, n):
        self.n = n; self.last = time.time(); self.ecrire()
        print("\r  " + self.ligne() + "   ", end="", flush=True)

    def ecrire(self):
        try:
            open(self.fichier, "w", encoding="utf-8").write(self.ligne() + "\n")
        except Exception:
            pass

    def _veille(self):
        while not self.fin:
            time.sleep(20)
            if not self.fin and time.time() - self.last >= 20:
                self.ecrire()
                print(("\r  " if self.N else "  ") + self.ligne() + ("   " if self.N else ""), end="" if self.N else "\n", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zone", default="nabeul_city", choices=CFG["zones"])
    ap.add_argument("--only", type=int, default=None, help="ne construire que N tuiles autour du départ du héros (test rapide)")
    ap.add_argument("--centre", default=None, help="avec --only : centre x,y en mètres (par défaut le départ du héros)")
    ap.add_argument("--tout", action="store_true", help="tout reconstruire, même les tuiles déjà à jour")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    t0 = time.time()
    raw = os.path.join(ROOT, "data", "raw", a.zone)
    out = os.path.join(ROOT, "web", "world", a.zone)
    os.makedirs(os.path.join(out, "tiles"), exist_ok=True)
    cache = os.path.join(ROOT, "data", "cache", f"{a.zone}.pkl")
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    suivi = Suivi(os.path.join(out, "progression.txt"))
    suivi.etape_(f"Chargement des données de {raw}")
    W = load_world(raw, CFG["zones"][a.zone]["bbox"])
    suivi.etape_("Données chargées, préparation des tuiles")
    print(f"  {len(W['buildings'])} bâtiments, {len(W['roads'])} tronçons de rue, {len(W['places'])} lieux "
          f"({time.time() - t0:.0f} s)", flush=True)
    pickle.dump(W, open(cache, "wb"), protocol=pickle.HIGHEST_PROTOCOL)

    # points de départ accrochés à la rue la plus proche
    init_worker(cache)
    rt = G["main_road_tree"]
    def snap(lonlat):
        p = Point(*xy(*lonlat))
        r = W["roads"][G["main_road_idx"][rt.nearest(p)]][0]
        s = nearest_points(r, p)[0]
        return [round(s.x, 1), round(s.y, 1)]
    ex = W["extent"]
    spawns = {}
    for k, v in CFG["points_de_depart"].items():
        px, py = xy(*v["lon_lat"])
        if ex[0] <= px <= ex[2] and ex[1] <= py <= ex[3]:  # seulement les points situés dans la zone
            sx, sy = snap(v["lon_lat"])
            spawns[k] = {"label": v["label"], "x": sx, "y": sy}
    hero = CFG["depart_heros"]
    hp = Point(*xy(*hero["lon_lat"]))
    best = None
    named = [r[0] for r in W["roads"] if r[2] and any(n in r[2] for n in hero["accrochage"]["rue"])]
    named_u = unary_union(named) if named else None
    for g, wdt in W["dry_lines"] + W["water_lines"]:
        if g.distance(hp) > 1500 or named_u is None:
            continue
        for r in W["roads"]:
            if r[1] not in ("primary", "secondary", "tertiary", "trunk", "unclassified", "residential") or not r[0].intersects(g):
                continue
            ip = r[0].intersection(g)
            for pt in getattr(ip, "geoms", [ip]):
                if pt.geom_type != "Point" or pt.distance(named_u) > 350:  # le tronçon qui franchit l oued est souvent sans nom
                    continue
                d0 = r[0].project(pt)  # se placer à ~25 m du milieu du lit, sur la chaussée
                cand = r[0].interpolate(max(0.0, d0 - (wdt / 2 + 8)))
                score = pt.distance(named_u) + (0 if r[1] in ("primary", "trunk") else 150)  # la grande avenue d'abord
                if best is None or score < best[0]:
                    best = (score, cand)
    hx, hy = (best[1].x, best[1].y) if best is not None else snap(hero["lon_lat"])
    spawns = {"heros": {"label": hero["label"], "x": round(hx, 1), "y": round(hy, 1)}, **spawns}
    print("  départ du héros :", spawns["heros"], "(croisement trouvé)" if best is not None else "(repli : rue la plus proche)")

    x0, y0, x1, y1 = W["extent"]
    tiles = [(i, j) for i in range(math.floor(x0 / S), math.floor((x1 - 1e-6) / S) + 1)
             for j in range(math.floor(y0 / S), math.floor((y1 - 1e-6) / S) + 1)]
    if a.only is not None:
        cx_, cy_ = (float(v) for v in a.centre.split(",")) if a.centre else (hx, hy)
        ci, cj = math.floor(cx_ / S), math.floor(cy_ / S)
        tiles = [(i, j) for i, j in tiles if abs(i - ci) <= a.only and abs(j - cj) <= a.only]
    # construction incrémentale : une tuile déjà construite avec le même code, les mêmes réglages et les mêmes données
    # n'est pas refaite (signature enregistrée à côté de chaque tuile). --tout pour tout refaire.
    import hashlib
    hs = hashlib.sha1()
    for f in [os.path.abspath(__file__)] + [os.path.join(ROOT, "config", n) for n in ("world.json", "hauteurs.json", "monuments.json")] \
            + sorted(os.path.join(ROOT, "web", "assets", "monuments", n) for n in (os.listdir(os.path.join(ROOT, "web", "assets", "monuments"))
                     if os.path.isdir(os.path.join(ROOT, "web", "assets", "monuments")) else [])):
        if os.path.exists(f):
            hs.update(open(f, "rb").read())
    for n in sorted(os.listdir(raw)):
        st = os.stat(os.path.join(raw, n)); hs.update(f"{n}:{st.st_size}:{int(st.st_mtime)}".encode())
    sig = hs.hexdigest()[:16]
    res, jobs = [], []
    for i, j in tiles:
        meta = os.path.join(out, "tiles", f"t_{i}_{j}.meta.json")
        old = None
        if not a.tout and os.path.exists(meta) and os.path.exists(meta.replace(".meta.json", ".glb")):
            try:
                old = json.load(open(meta, encoding="utf-8"))
            except Exception:
                old = None
        if old and old.get("signature") == sig:
            res.append(old["tuile"])
        elif old and old.get("signature") == sig + ":vide":
            pass
        else:
            jobs.append((i, j, out))
    print(f"{len(tiles)} tuiles de {S:.0f} m : {len(tiles) - len(jobs)} déjà à jour, {len(jobs)} à construire avec {a.workers} cœurs …", flush=True)
    suivi.N = len(jobs); suivi.t_tuiles = time.time(); suivi.tuile(0)

    def keep(jb, r):
        meta = os.path.join(out, "tiles", f"t_{jb[0]}_{jb[1]}.meta.json")
        if r:
            json.dump({"signature": sig, "tuile": r}, open(meta, "w", encoding="utf-8"))
        else:   # tuile vide (mer) : on s'en souvient aussi
            os.makedirs(os.path.dirname(meta), exist_ok=True)
            open(meta.replace(".meta.json", ".glb"), "a").close()
            json.dump({"signature": sig + ":vide"}, open(meta, "w", encoding="utf-8"))
    if a.workers <= 1:
        for n, jb in enumerate(jobs, 1):
            r = build_tile(jb)
            keep(jb, r)
            if r: res.append(r)
            suivi.tuile(n)
    else:
        with ProcessPoolExecutor(max_workers=a.workers, initializer=init_worker, initargs=(cache,)) as ex:
            futs = {ex.submit(build_tile, jb): jb for jb in jobs}
            for n, f in enumerate(as_completed(futs), 1):
                try:
                    r = f.result()
                    keep(futs[f], r)
                    if r: res.append(r)
                except Exception as e:
                    print(f"\n  [!!] une tuile a échoué : {e}", flush=True)
                suivi.tuile(n)
    print()
    suivi.N = 0; suivi.etape_("Tuiles terminées : mini-carte et fichiers du monde")

    mpp = max(2.0, max(x1 - x0, y1 - y0) / 4096)
    minimap(W, os.path.join(out, "minimap.jpg"), [x0, y0, x1, y1], mpp)
    known = sum(1 for b in W["buildings"] if b["known"])
    world = {
        "nom": CFG["nom"], "zone": a.zone, "label": CFG["zones"][a.zone]["label"], "origine_lon_lat": ORIGIN,
        "taille_tuile_m": S, "emprise": [x0, y0, x1, y1], "minimap": {"fichier": "minimap.jpg", "emprise": [x0, y0, x1, y1]},
        "points_de_depart": spawns, "tuiles": sorted(res, key=lambda r: (r["i"], r["j"])),
        **chemins_de_fer(W),
        "lieux": [p for p in W["places"] if x0 <= p["x"] <= x1 and y0 <= p["y"] <= y1],
        "quartiers": W.get("quartiers", []),
        "rues_index": rues_index(W),
        "stats": {"batiments": len(W["buildings"]), "hauteur_connue": known, "lieux": len(W["places"]),
                  "tuiles": len(res), "taille_mo": round(sum(r["ko"] for r in res) / 1024, 1),
                  "duree_s": round(time.time() - t0)},
        "credits": "Bâtiments, rues, lieux : Overture Maps Foundation (dont © contributeurs OpenStreetMap, ODbL ; "
                   "Microsoft ML Buildings ; Google Open Buildings). Relief : Copernicus DEM GLO-30 © DLR/Airbus.",
    }
    json.dump(world, open(os.path.join(out, "world.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(world["stats"], ensure_ascii=False))
    if W.get("adresses"):
        json.dump(W["adresses"], open(os.path.join(out, "adresses.json"), "w", encoding="utf-8"), ensure_ascii=False)
    if W.get("liste_mosquees"):
        with open(os.path.join(out, "mosquees.txt"), "w", encoding="utf-8") as f_:
            f_.write("Mosquées de la carte (envoie une photo de celles que tu veux voir exactement comme en vrai)\n\n")
            for m_ in sorted(W["liste_mosquees"], key=lambda m: m["nom"]):
                f_.write(f"- {m_['nom']} — {m_['lat']}, {m_['lon']} — minaret {'exact (OSM)' if m_['minaret_exact'] else 'estimé'} — {m_['source']}\n")
        print(f"  liste des mosquées : {os.path.join(out, 'mosquees.txt')}")
    suivi.fin = True
    try:
        open(os.path.join(out, "progression.txt"), "w", encoding="utf-8").write(f"terminé en {suivi.hms(time.time() - suivi.t0)}\n")
    except Exception:
        pass
    print(f"Monde prêt dans {out}\nÉtape suivante : python tools/serve.py puis ouvre http://localhost:8000")


if __name__ == "__main__":
    main()
