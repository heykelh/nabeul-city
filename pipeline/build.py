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


def to_local(g):
    g = shapely.transform(g, lambda c: np.column_stack(xy(c[:, 0], c[:, 1])))
    return shapely.set_precision(g, 0.01)  # grille de 1 cm : évite les erreurs de calcul sur des bords presque confondus


PREC = [0.0]


def P(g):
    """en cas de nouvel essai après une erreur géométrique, on arrondit les résultats intermédiaires à 5 cm"""
    return shapely.set_precision(g, PREC[0]).buffer(0) if PREC[0] and not g.is_empty else g


# ============================================================ styles
ROAD_W = {"motorway": 14, "trunk": 11, "primary": 9, "secondary": 8, "tertiary": 7, "unclassified": 6, "residential": 5,
          "living_street": 4, "service": 3.5, "pedestrian": 4, "track": 3, "footway": 1.6, "path": 1.4, "steps": 1.6,
          "cycleway": 1.8, "bridleway": 1.5, "unknown": 4}
URBAN_ROADS = {"primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "trunk"}
COL = {
    "Sol": (214, 198, 166), "Routes": (78, 78, 82), "Pistes": (176, 150, 112), "Trottoirs": (196, 192, 184),
    "Lit_oued_sec": (188, 160, 118), "Eau": (60, 125, 160), "Piscines": (64, 170, 214), "Plage": (238, 214, 168),
    "Parcs": (126, 170, 96), "Terrains_sport": (96, 150, 80), "Cimetieres": (170, 168, 150), "Cultures": (168, 170, 104),
    "Vergers": (150, 160, 96), "Foret": (92, 126, 74), "Garrigue": (160, 156, 104), "Prairie": (150, 176, 100),
    "Sol_nu": (222, 204, 168), "Voie_ferree": (110, 96, 84), "Murs": (244, 241, 234), "Clotures": (150, 150, 140),
    "Portes_fenetres_bleues": (31, 94, 168), "Toits": (212, 204, 190),
}
COVER = {"forest": "Foret", "shrub": "Garrigue", "grass": "Prairie", "crop": "Cultures", "barren": "Sol_nu",
         "wetland": "Prairie", "moss": "Prairie"}
LANDUSE = {"park": "Parcs", "garden": "Parcs", "grass": "Parcs", "village_green": "Parcs", "recreation_ground": "Parcs",
           "pitch": "Terrains_sport", "stadium": "Terrains_sport", "track": "Terrains_sport", "cemetery": "Cimetieres",
           "grave_yard": "Cimetieres", "farmland": "Cultures", "orchard": "Vergers", "vineyard": "Vergers",
           "plant_nursery": "Vergers", "meadow": "Prairie", "beach_resort": "Plage"}
# Palette des façades relevée sur des photos de rue de Nabeul : chaux blanche dominante, crème, gris clair,
# un peu de pastel et quelques maisons en brique non enduites (chantiers).
WALLS = ([(246, 244, 238)] * 10 + [(238, 232, 218)] * 4 + [(226, 228, 228)] * 2 +
         [(240, 226, 200), (232, 214, 190), (222, 232, 238)] + [(176, 98, 70)])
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

    # --- relief : modèle de SURFACE 30 m -> lissage fort pour ne garder que la pente du sol
    with rasterio.open(os.path.join(raw, "relief_copernicus_30m.tif")) as src:
        dem = src.read(1).astype(float)
        T = src.transform
    dem = gaussian_filter(np.where(dem < -5, 0, dem), sigma=2.2)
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
                if cls in ("hotel", "apartments"):
                    fl = rnd.choice([4, 5, 6])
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

    # --- lieux
    W["places"] = []
    for f in feats("place"):
        g, p = f["geometry"], f["properties"]
        nm = (p.get("names") or {}).get("primary") if p.get("names") else None
        if g["type"] != "Point" or not nm:
            continue
        x, y = xy(*g["coordinates"][:2])
        cat = (p.get("categories") or {}).get("primary") or ""
        W["places"].append({"nom": nm, "categorie": cat, "type_fr": CAT_FR.get(cat, cat.replace("_", " ").capitalize() or "Lieu"),
                            "x": round(float(x), 1), "y": round(float(y), 1)})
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


def prism(poly, z0, h, wall, parapet=True):
    m = trimesh.creation.extrude_polygon(poly, h)
    m.apply_translation([0, 0, z0])
    c = np.tile(np.array([*wall, 255], dtype=np.uint8), (len(m.faces), 1))
    c[m.face_normals[:, 2] > 0.9] = [*COL["Toits"], 255]
    m.visual.face_colors = c
    parts = [m]
    if parapet and poly.area > 60:
        ring = poly.difference(poly.buffer(-0.35))
        for g in getattr(ring, "geoms", [ring]):
            try:
                p = trimesh.creation.extrude_polygon(g, 0.9)
                p.apply_translation([0, 0, z0 + h])
                parts.append(color(p, wall))
            except Exception:
                pass
    return trimesh.util.concatenate(parts)


def vertical(poly, h, rgb, extra=0.3):
    """mur posé sur le relief (base sous le sol, hauteur constante au-dessus du point le plus haut)"""
    xs, ys = np.array(poly.exterior.coords).T
    hz = H(xs, ys)
    m = trimesh.creation.extrude_polygon(poly, float(hz.max() - hz.min()) + h + extra)
    m.apply_translation([0, 0, float(hz.min()) - extra])
    return color(m, rgb)


def tree_mesh(rnd, x, y, kind):
    z = float(H(x, y))
    if kind == "palm":
        h = rnd.uniform(6, 9)
        a = trimesh.creation.cylinder(radius=0.25, height=h, sections=6); a.apply_translation((x, y, z + h / 2))
        b = trimesh.creation.cone(radius=2.6, height=1.6, sections=7)
        b.apply_transform(trimesh.transformations.rotation_matrix(math.pi, (1, 0, 0))); b.apply_translation((x, y, z + h + 0.8))
        return [color(a, (120, 92, 60)), color(b, (62, 128, 58))]
    if kind in ("bush", "bush_lit"):  # bush_lit : posé au fond du lit de l'oued (1,6 m plus bas)
        b = trimesh.creation.icosphere(subdivisions=0, radius=rnd.uniform(0.8, 1.4))
        b.apply_translation((x, y, z + (-1.0 if kind == "bush_lit" else 0.5)))
        return [color(b, (110, 128, 76))]
    h = rnd.uniform(2.5, 4) if kind == "tree" else rnd.uniform(1.6, 2.4)   # "olive" : arbre de verger, plus bas
    r = rnd.uniform(1.6, 2.6) if kind == "tree" else rnd.uniform(1.3, 1.9)
    a = trimesh.creation.cylinder(radius=0.18, height=h, sections=5); a.apply_translation((x, y, z + h / 2))
    b = trimesh.creation.icosphere(subdivisions=0, radius=r); b.apply_translation((x, y, z + h + r * 0.6))
    return [color(a, (110, 86, 60)), color(b, (78, 120, 62) if kind == "tree" else (120, 136, 88))]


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
    rnd = random.Random(i * 100003 + j)
    x0, y0 = i * S, j * S
    T = box(x0, y0, x0 + S, y0 + S)
    TB = T.buffer(40)
    sea = W["ocean"].intersection(T.buffer(80)) if not W["ocean"].is_empty else Polygon()
    land = T.difference(sea)
    if land.area < 1:
        return None

    # --- rues
    roads, tracks, sidew, road_lines = [], [], [], []
    for k in q(G["road_tree"], TB):
        g, cls, nm, unpaved = W["roads"][k]
        w = ROAD_W.get(cls, 4)
        (tracks if unpaved else roads).append(g.buffer(w / 2, cap_style=1, join_style=1))
        if cls in URBAN_ROADS and not unpaved:
            sidew.append(g.buffer(w / 2 + 1.8, cap_style=2, join_style=1))
        road_lines.append((g, cls))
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
    L["Pistes"] = color(nappe(track_u, 0.04), COL["Pistes"])
    L["Voie_ferree"] = color(nappe(rail_u, 0.08), COL["Voie_ferree"])
    # le lit et l'eau débordent de 1,5 m sous les berges : aucune fente au bord
    L["Eau"] = color(nappe(P(water_u.buffer(1.5).intersection(land)), -0.35), COL["Eau"])
    L["Lit_oued_sec"] = color(nappe(P(dry_u.buffer(1.5).intersection(land).difference(all_roads)), -1.6), COL["Lit_oued_sec"])
    L["Piscines"] = color(nappe(pool_u, 0.1), COL["Piscines"])
    # berges de l'oued : petit talus vertical pour que le lit paraisse encaissé
    if not dry_u.is_empty:
        bank = dry_u.buffer(0.6).difference(dry_u).intersection(land).difference(all_roads)
        bm = [vertical(g, 0.0, COL["Lit_oued_sec"], extra=1.7) for g in getattr(bank, "geoms", [bank])
              if g.geom_type == "Polygon" and g.area > 0.3]
        L["Berges_oued"] = trimesh.util.concatenate(bm) if bm else None

    # --- bâtiments, portes, fenêtres, murs de villa
    bk, be, doors, villa, foots = [], [], [], [], []
    for k, p, b in blds:
        xs, ys = np.array(p.exterior.coords).T
        hz = H(xs, ys)
        base = float(hz.min()) - 0.4
        h = b["h"] + float(hz.max() - hz.min()) + 0.4
        wall = (248, 246, 240) if b["cls"] in ("mosque", "religious") else rnd.choice(WALLS)
        try:
            m = prism(p, base, h, wall)
        except Exception:
            continue
        (bk if b["known"] else be).append(m)
        foots.append([[round(a, 1), round(c, 1)] for a, c in p.exterior.coords[:-1]])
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
        floors = max(1, int(round(b["h"] / 3.2)))
        zf = float(H(mx, my))
        items = [(0.0, 2.3, 1.3, 0.0)] + [(3.2 * fl + 1.0, 1.3, 1.1, off) for fl in range(1, floors)
                                           for off in ((-Ln / 4, Ln / 4) if Ln > 8 else (0.0,))]
        if Ln > 8:
            items += [(1.0, 1.3, 1.1, -Ln / 4), (1.0, 1.3, 1.1, Ln / 4)]
        for zz, hh, ww, off in items:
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
                        foots.append([[round(a, 1), round(c, 1)] for a, c in g.exterior.coords[:-1]])
                if rnd.random() < 0.5:
                    tx, ty = mx + nx * 2.6 + rnd.uniform(-2, 2), my + ny * 2.6 + rnd.uniform(-2, 2)
                    if not all_roads.contains(Point(tx, ty)) and not p.buffer(0.8).contains(Point(tx, ty)):
                        villa += tree_mesh(rnd, tx, ty, rnd.choice(["palm", "tree", "tree"]))
    L["Batiments_hauteur_connue"] = trimesh.util.concatenate(bk) if bk else None
    L["Batiments_hauteur_estimee"] = trimesh.util.concatenate(be) if be else None
    L["Portes_fenetres_bleues"] = color(trimesh.util.concatenate(doors), COL["Portes_fenetres_bleues"]) if doors else None
    L["Villas_murs_jardins"] = trimesh.util.concatenate(villa) if villa else None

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

    # --- végétation : palmiers des avenues, parcs, forêts, garrigue, vergers (oliviers)
    veg = []
    for g, cls in road_lines:
        if cls in ("primary", "secondary", "trunk"):
            g2 = g.intersection(T)
            for part in getattr(g2, "geoms", [g2]):
                if part.geom_type != "LineString":
                    continue
                for dd in np.arange(11, part.length, 22):
                    pt = part.interpolate(dd)
                    off = ROAD_W.get(cls, 8) / 2 + 1.0
                    # palmier sur le terre-plein central des grandes avenues, sinon sur le trottoir
                    if land.contains(pt) and not bld_near.buffer(1).contains(pt) and not water_u.contains(pt):
                        veg += tree_mesh(rnd, pt.x, pt.y, "palm")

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
    if not dry_u.is_empty:  # touffes et lauriers-roses dans le lit sec
        scatter(dry_u.buffer(-3), 1 / 180, 150, "bush_lit")
    if "Foret" in layers_poly:
        scatter(layers_poly["Foret"], 1 / 110, 450, "tree")
    if "Garrigue" in layers_poly:
        scatter(layers_poly["Garrigue"], 1 / 350, 200, "bush")
    if "Vergers" in layers_poly:
        scatter(layers_poly["Vergers"], 1 / 64, 600, "olive")
    L["Vegetation"] = trimesh.util.concatenate(veg) if veg else None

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
    scene.export(os.path.join(outdir, "tiles", tid + ".glb"))
    # relief local de la tuile (51 x 51 points, pas de 10 m) pour poser le personnage
    gxs = x0 + np.arange(0, S + 0.1, GRID)
    gys = y0 + np.arange(0, S + 0.1, GRID)
    GX, GY = np.meshgrid(gxs, gys)
    hm = np.round(H(GX, GY) * 10).astype(int)
    json.dump({"id": tid, "x0": x0, "y0": y0, "taille": S, "pas_relief": GRID, "n": len(gxs),
               "relief_dm": hm.ravel().tolist(), "collisions": foots},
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
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zone", default="nabeul_city", choices=CFG["zones"])
    ap.add_argument("--only", type=int, default=None, help="ne construire que N tuiles autour du départ du héros (test rapide)")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    t0 = time.time()
    raw = os.path.join(ROOT, "data", "raw", a.zone)
    out = os.path.join(ROOT, "web", "world", a.zone)
    os.makedirs(os.path.join(out, "tiles"), exist_ok=True)
    cache = os.path.join(ROOT, "data", "cache", f"{a.zone}.pkl")
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    print(f"Chargement des données de {raw} …", flush=True)
    W = load_world(raw, CFG["zones"][a.zone]["bbox"])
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
        ci, cj = math.floor(hx / S), math.floor(hy / S)
        tiles = [(i, j) for i, j in tiles if abs(i - ci) <= a.only and abs(j - cj) <= a.only]
    print(f"Construction de {len(tiles)} tuiles de {S:.0f} m avec {a.workers} cœurs …", flush=True)
    res = []
    jobs = [(i, j, out) for i, j in tiles]
    if a.workers <= 1:
        for n, jb in enumerate(jobs, 1):
            r = build_tile(jb)
            if r: res.append(r)
            print(f"\r  {n}/{len(jobs)}", end="", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=a.workers, initializer=init_worker, initargs=(cache,)) as ex:
            futs = [ex.submit(build_tile, jb) for jb in jobs]
            for n, f in enumerate(as_completed(futs), 1):
                try:
                    r = f.result()
                    if r: res.append(r)
                except Exception as e:
                    print(f"\n  [!!] une tuile a échoué : {e}", flush=True)
                print(f"\r  {n}/{len(jobs)}", end="", flush=True)
    print()

    mpp = max(2.0, max(x1 - x0, y1 - y0) / 4096)
    minimap(W, os.path.join(out, "minimap.jpg"), [x0, y0, x1, y1], mpp)
    known = sum(1 for b in W["buildings"] if b["known"])
    world = {
        "nom": CFG["nom"], "zone": a.zone, "label": CFG["zones"][a.zone]["label"], "origine_lon_lat": ORIGIN,
        "taille_tuile_m": S, "emprise": [x0, y0, x1, y1], "minimap": {"fichier": "minimap.jpg", "emprise": [x0, y0, x1, y1]},
        "points_de_depart": spawns, "tuiles": sorted(res, key=lambda r: (r["i"], r["j"])),
        "lieux": [p for p in W["places"] if x0 <= p["x"] <= x1 and y0 <= p["y"] <= y1],
        "stats": {"batiments": len(W["buildings"]), "hauteur_connue": known, "lieux": len(W["places"]),
                  "tuiles": len(res), "taille_mo": round(sum(r["ko"] for r in res) / 1024, 1),
                  "duree_s": round(time.time() - t0)},
        "credits": "Bâtiments, rues, lieux : Overture Maps Foundation (dont © contributeurs OpenStreetMap, ODbL ; "
                   "Microsoft ML Buildings ; Google Open Buildings). Relief : Copernicus DEM GLO-30 © DLR/Airbus.",
    }
    json.dump(world, open(os.path.join(out, "world.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(world["stats"], ensure_ascii=False))
    print(f"Monde prêt dans {out}\nÉtape suivante : python tools/serve.py puis ouvre http://localhost:8000")


if __name__ == "__main__":
    main()
