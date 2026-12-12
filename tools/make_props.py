"""
Modèles 3D détaillés des objets répétés (palmier, ficus taillé, araucaria, arbre, buisson, voiture, lampadaire double).
Un modèle par fichier, affiché des milliers de fois par le jeu (instanciation) : on peut donc soigner les détails.

    python tools/make_props.py  ->  web/assets/props/*.glb

Noms des parties lus par le jeu : « Feuilles » (balancent au vent), « Carrosserie » (couleur par voiture),
« Taxi » (lanterne, seulement sur les taxis jaunes), « Lampe » (s'allume la nuit).
"""
import math
import os

import numpy as np
import trimesh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "assets", "props")
rng = np.random.default_rng(11)


def col(m, c):
    m.visual.vertex_colors = np.tile(np.array([*c, 255], np.uint8), (len(m.vertices), 1))
    return m


def cat(ms):
    return trimesh.util.concatenate([m for m in ms if m is not None and len(m.faces)])


def tr(m, x=0, y=0, z=0):
    m.apply_translation((x, y, z)); return m


def rot(m, ang, axis):
    m.apply_transform(trimesh.transformations.rotation_matrix(ang, axis)); return m


def double_side(m):
    """face avant + face arrière avec leurs propres sommets (sinon les normales s'annulent et la feuille devient noire)"""
    n = len(m.vertices)
    f = m.faces[:, ::-1] + n
    vc = m.visual.vertex_colors
    return trimesh.Trimesh(np.vstack([m.vertices, m.vertices]), np.vstack([m.faces, f]),
                           vertex_colors=np.vstack([vc, (vc.astype(np.float32) * [0.85, 0.85, 0.85, 1]).astype(np.uint8)]), process=False)


def lumpy(r, sub=2, amp=0.18, seed=0):
    s = trimesh.creation.icosphere(subdivisions=sub, radius=r)
    g = np.random.default_rng(seed)
    v = s.vertices
    n = v / np.linalg.norm(v, axis=1, keepdims=True)
    noise = np.sin(n[:, 0] * 5.1 + seed) * np.sin(n[:, 1] * 4.3 + seed * 2) * np.sin(n[:, 2] * 3.7) + g.normal(0, 0.25, len(v))
    s.vertices = v * (1 + amp * noise[:, None])
    return s


def shade_leaves(m, base, var=18, seed=0):
    """feuillage : variation de vert, plus clair en haut (lumière), plus sombre en dessous"""
    g = np.random.default_rng(seed)
    z = m.vertices[:, 2]
    t = (z - z.min()) / max(float(np.ptp(np.asarray(z))), 1e-6)
    c = np.array(base, float)[None, :] * (0.72 + 0.4 * t[:, None]) + g.normal(0, var, (len(z), 1))
    m.visual.vertex_colors = np.column_stack([np.clip(c, 0, 255), np.full(len(z), 255)]).astype(np.uint8)
    return m


LOD = [""]   # "" = détaillé (près du joueur), "_lo" = simplifié (au loin)


def save(name, parts):
    sc = trimesh.Scene()
    for pname, m in parts.items():
        m = m.copy()
        m.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, (1, 0, 0)))   # Z en haut -> Y en haut
        sc.add_geometry(m, node_name=pname, geom_name=pname)
    sc.export(os.path.join(OUT, name + LOD[0] + ".glb"), file_type="glb", include_normals=True)
    print(f"  {name + LOD[0]:12s} {sum(len(g.faces) for g in sc.geometry.values()):6d} triangles")


# ---------------------------------------------------------------- palmier (dattier)
def palm():
    h = 7.5
    trunk = []
    NS = 9 if not LOD[0] else 4
    for k in range(NS):                                    # stipe annelé, légèrement courbé
        z0, z1 = h * k / NS, h * (k + 1) / NS
        bend = 0.35 * (z0 / h) ** 2
        seg = trimesh.creation.cone(radius=0.3 - 0.07 * k / 18, height=(z1 - z0) * 1.6, sections=9)
        seg = trimesh.creation.cylinder(radius=0.3 - 0.07 * k / 18, height=z1 - z0, sections=7)
        tr(seg, bend, 0, (z0 + z1) / 2)
        trunk.append(col(seg, (128, 100, 70) if k % 2 else (112, 88, 62)))
        if not LOD[0] and k % 2 == 0:
            ring = trimesh.creation.cylinder(radius=0.33 - 0.07 * k / 18, height=0.06, sections=7)
            trunk.append(col(tr(ring, bend, 0, z0), (98, 76, 54)))
    top = (0.35, 0, h)
    fronds = []
    NF = 14 if not LOD[0] else 8
    for f in range(NF):
        a = 2 * math.pi * f / NF + rng.uniform(-0.15, 0.15)
        up = rng.uniform(-0.1, 0.55) if f % 2 else rng.uniform(0.25, 0.8)
        L = rng.uniform(3.4, 4.3)
        n = 6 if not LOD[0] else 3
        verts, faces = [], []
        for i in range(n + 1):
            t = i / n
            dist = L * t
            zz = math.sin(up) * dist - 1.6 * t * t * L / 4           # la palme retombe
            w = 0.55 * math.sin(math.pi * min(1, t * 1.15)) + 0.05
            cx, cy = top[0] + math.cos(a) * dist * math.cos(up), top[1] + math.sin(a) * dist * math.cos(up)
            px, py = -math.sin(a) * w, math.cos(a) * w
            fold = 0.18 * w                                         # nervure centrale en V
            verts += [(cx - px, cy - py, top[2] + zz - fold), (cx, cy, top[2] + zz), (cx + px, cy + py, top[2] + zz - fold)]
            if i:
                b = (i - 1) * 3
                faces += [(b, b + 3, b + 4), (b, b + 4, b + 1), (b + 1, b + 4, b + 5), (b + 1, b + 5, b + 2)]
        m = trimesh.Trimesh(np.array(verts), np.array(faces), process=False)
        m = shade_leaves(m, (70, 128, 60), 10, f)
        fronds.append(double_side(m))
    dates = []
    for k in range(5 if not LOD[0] else 0):
        a = rng.uniform(0, 2 * math.pi)
        d = trimesh.creation.icosphere(subdivisions=1, radius=0.22)
        dates.append(col(tr(d, top[0] + math.cos(a) * 0.4, math.sin(a) * 0.4, h - 0.45), (196, 120, 40)))
    save("palm", {"Tronc": cat(trunk + dates), "Feuilles": cat(fronds)})


# ---------------------------------------------------------------- ficus taillé en boîte (avenues de Nabeul)
def ficus():
    trunk = [col(tr(trimesh.creation.cylinder(radius=0.2, height=3.0, sections=8), 0, 0, 1.5), (118, 100, 82))]
    trunk.append(col(tr(trimesh.creation.cylinder(radius=0.225, height=1.3, sections=8), 0, 0, 0.65), (244, 244, 240)))
    for k in range(3):                                      # départ des branches
        a = 2 * math.pi * k / 3
        br = trimesh.creation.cylinder(radius=0.09, height=1.4, sections=6)
        rot(br, 0.7, (-math.sin(a), math.cos(a), 0)); tr(br, math.cos(a) * 0.35, math.sin(a) * 0.35, 2.9)
        trunk.append(col(br, (110, 92, 74)))
    blobs = []
    for k in range(11 if not LOD[0] else 4):
        a = rng.uniform(0, 2 * math.pi); r = rng.uniform(0, 2.2) if not LOD[0] else rng.uniform(0.8, 1.6)
        b = lumpy(rng.uniform(1.1, 1.5) if not LOD[0] else 1.9, 1, 0.16, k)
        b.apply_scale((1, 1, 0.8))
        tr(b, math.cos(a) * r, math.sin(a) * r, 3.9 + rng.uniform(-0.25, 0.35))
        blobs.append(b)
    can = cat(blobs)
    v = can.vertices
    v[:, 2] = np.clip(v[:, 2], 3.0, 4.9)                    # taille plate dessus et dessous
    rr = np.hypot(v[:, 0], v[:, 1]); lim = 3.3
    v[:, :2] *= np.where(rr > lim, lim / np.maximum(rr, 1e-6), 1)[:, None]
    can.vertices = v
    save("ficus", {"Tronc": cat(trunk), "Feuilles": shade_leaves(can, (64, 108, 58), 14, 3)})


# ---------------------------------------------------------------- arbre feuillu (jardins, parcs)
def tree():
    trunk = [col(tr(trimesh.creation.cylinder(radius=0.18, height=3.2, sections=7), 0, 0, 1.6), (110, 88, 64))]
    trunk.append(col(tr(trimesh.creation.cylinder(radius=0.205, height=1.1, sections=7), 0, 0, 0.55), (240, 240, 236)))
    blobs = []
    for k in range(7 if not LOD[0] else 3):
        a = rng.uniform(0, 2 * math.pi); r = rng.uniform(0, 1.2)
        blobs.append(tr(lumpy(rng.uniform(1.0, 1.5), 1, 0.2, k + 20), math.cos(a) * r, math.sin(a) * r, 4.0 + rng.uniform(-0.4, 0.8)))
    save("tree", {"Tronc": cat(trunk), "Feuilles": shade_leaves(cat(blobs), (78, 120, 62), 16, 5)})


def bush():
    blobs = [tr(lumpy(rng.uniform(0.5, 0.8), 1, 0.2, k + 40), rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), 0.55) for k in range(4)]
    save("bush", {"Feuilles": shade_leaves(cat(blobs), (96, 128, 70), 14, 7)})


# ---------------------------------------------------------------- araucaria (pin de Norfolk)
def araucaria():
    h = 14
    parts = [col(tr(trimesh.creation.cone(radius=0.3, height=h + 1, sections=8), 0, 0, 0), (104, 82, 62))]
    needles = []
    for t in np.linspace(0.22, 0.97, 10 if not LOD[0] else 5):
        z = h * t
        R = (1 - t) * 3.6 + 0.5
        n = 6
        off = rng.uniform(0, 1)
        for k in range(n):
            a = 2 * math.pi * (k + off) / n
            br = trimesh.creation.box(extents=(R, 0.08, 0.08))
            tr(br, R / 2, 0, 0); rot(br, -0.12, (0, 1, 0)); rot(br, a, (0, 0, 1)); tr(br, 0, 0, z)
            parts.append(col(br, (96, 76, 58)))
            tuft = trimesh.creation.box(extents=(R * 0.95, 0.55, 0.22))
            tr(tuft, R * 0.52, 0, -0.05); rot(tuft, -0.14, (0, 1, 0)); rot(tuft, a, (0, 0, 1)); tr(tuft, 0, 0, z)
            needles.append(tuft)
    cap = tr(trimesh.creation.cone(radius=0.5, height=1.4, sections=8), 0, 0, h)
    needles.append(cap)
    save("araucaria", {"Tronc": cat(parts), "Feuilles": shade_leaves(cat(needles), (44, 90, 50), 10, 9)})


# ---------------------------------------------------------------- voiture (berline compacte, taxi possible)
def car():
    # silhouette de côté (x le long de la voiture, z hauteur), extrudée sur la largeur
    prof = [(-2.05, 0.28), (2.05, 0.28), (2.1, 0.55), (2.0, 0.78), (1.1, 0.86), (0.55, 1.36), (-0.95, 1.4), (-1.6, 0.96),
            (-2.1, 0.88), (-2.12, 0.5)]
    from shapely.geometry import Polygon
    body = trimesh.creation.extrude_polygon(Polygon(prof), 1.72)
    rot(body, math.pi / 2, (1, 0, 0)); tr(body, 0, 0.86, 0)
    body = col(body, (236, 236, 236))
    glass_prof = [(1.0, 0.9), (0.52, 1.3), (-0.9, 1.33), (-1.48, 0.95)]
    glass = trimesh.creation.extrude_polygon(Polygon(glass_prof), 1.76)
    rot(glass, math.pi / 2, (1, 0, 0)); tr(glass, 0, 0.88, 0)
    glass = col(glass, (36, 46, 56))
    parts = [glass]
    for x in (1.3, -1.3):
        for y in (0.82, -0.82):
            w = trimesh.creation.cylinder(radius=0.31, height=0.22, sections=14); rot(w, math.pi / 2, (1, 0, 0)); tr(w, x, y, 0.31)
            hub = trimesh.creation.cylinder(radius=0.17, height=0.24, sections=10); rot(hub, math.pi / 2, (1, 0, 0)); tr(hub, x, y, 0.31)
            parts += [col(w, (24, 24, 26)), col(hub, (170, 172, 176))]
    for y in (0.6, -0.6):
        parts.append(col(tr(trimesh.creation.box(extents=(0.06, 0.32, 0.12)), 2.08, y, 0.66), (250, 250, 236)))
        parts.append(col(tr(trimesh.creation.box(extents=(0.06, 0.3, 0.12)), -2.12, y, 0.74), (190, 24, 24)))
    parts.append(col(tr(trimesh.creation.box(extents=(0.1, 1.6, 0.14)), 2.1, 0, 0.36), (40, 40, 42)))     # pare-chocs
    parts.append(col(tr(trimesh.creation.box(extents=(0.1, 1.6, 0.14)), -2.14, 0, 0.4), (40, 40, 42)))
    taxi = col(tr(trimesh.creation.box(extents=(0.55, 0.22, 0.2)), -0.2, 0, 1.5), (245, 245, 240))
    save("car", {"Carrosserie": body, "Details": cat(parts), "Taxi": taxi})


# ---------------------------------------------------------------- lampadaire double (corniche)
def lamp2():
    pole = col(tr(trimesh.creation.cone(radius=0.16, height=9.6, sections=10), 0, 0, 0), (236, 236, 232))
    base = col(tr(trimesh.creation.cylinder(radius=0.28, height=0.6, sections=10), 0, 0, 0.3), (220, 220, 214))
    arms, heads = [], []
    for sgn in (-1, 1):
        for k in range(4):
            t0, t1 = k / 4, (k + 1) / 4
            p0 = (0, sgn * 1.6 * t0, 8.6 + 0.4 * math.sin(math.pi * t0))
            p1 = (0, sgn * 1.6 * t1, 8.6 + 0.4 * math.sin(math.pi * t1))
            seg = trimesh.creation.cylinder(radius=0.05, segment=[p0, p1], sections=6)
            arms.append(col(seg, (236, 236, 232)))
        hd = trimesh.creation.box(extents=(0.32, 0.6, 0.14)); tr(hd, 0, sgn * 1.65, 8.5)
        heads.append(col(hd, (250, 238, 210)))
    save("lamp2", {"Mat": cat([pole, base] + arms), "Lampe": cat(heads)})


# ---------------------------------------------------------------- olivier
def olive():
    trunk = []
    for k in range(3):                                   # tronc noueux en trois brins
        a = 2 * math.pi * k / 3
        br = trimesh.creation.cylinder(radius=0.16, height=1.9, sections=6)
        rot(br, 0.25, (-math.sin(a), math.cos(a), 0)); tr(br, math.cos(a) * 0.2, math.sin(a) * 0.2, 0.9)
        trunk.append(col(br, (104, 92, 78)))
    blobs = [tr(lumpy(rng.uniform(0.9, 1.3), 1, 0.25, k + 60), rng.uniform(-1, 1), rng.uniform(-1, 1), 2.4 + rng.uniform(-0.2, 0.3))
             for k in range(5 if not LOD[0] else 2)]
    can = cat(blobs); can.apply_scale((1, 1, 0.75)); tr(can, 0, 0, 0.6)
    save("olive", {"Tronc": cat(trunk), "Feuilles": shade_leaves(can, (120, 132, 96), 12, 11)})


# ---------------------------------------------------------------- cyprès
def cypress():
    trunk = col(tr(trimesh.creation.cylinder(radius=0.15, height=1.2, sections=6), 0, 0, 0.6), (100, 82, 64))
    c = lumpy(1.0, 2 if not LOD[0] else 1, 0.12, 70)
    c.apply_scale((1.0, 1.0, 4.6)); tr(c, 0, 0, 5.4)
    save("cypress", {"Tronc": trunk, "Feuilles": shade_leaves(c, (40, 78, 46), 8, 13)})


# ---------------------------------------------------------------- pylône haute tension en treillis
def pylone():
    parts = []
    H_, base, top = 26.0, 3.2, 0.8
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(trimesh.creation.cylinder(radius=0.09, segment=[(sx * base, sy * base, 0), (sx * top, sy * top, H_)], sections=4))
    for k in range(9):                                   # entretoises en croix
        z0, z1 = H_ * k / 9, H_ * (k + 1) / 9
        w0, w1 = base + (top - base) * k / 9, base + (top - base) * (k + 1) / 9
        for (ax, ay), (bx, by) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            parts.append(trimesh.creation.cylinder(radius=0.05, segment=[(ax * w0, ay * w0, z0), (bx * w1, by * w1, z1)], sections=3))
    for z in (19.0, 23.0):                               # bras porte-câbles
        parts.append(tr(trimesh.creation.box(extents=(0.3, 9.0, 0.3)), 0, 0, z))
        for y in (-4.2, 0, 4.2):
            parts.append(tr(trimesh.creation.cylinder(radius=0.08, height=1.0, sections=4), 0, y, z - 0.6))
    save("pylone", {"Mat": col(cat(parts), (150, 152, 150))})


# ---------------------------------------------------------------- panneau publicitaire sur deux pieds
def panneau():
    posts = [tr(trimesh.creation.cylinder(radius=0.18, height=5.5, sections=8), 0, y, 2.75) for y in (-2.0, 2.0)]
    frame = tr(trimesh.creation.box(extents=(0.25, 6.4, 3.4)), 0, 0, 6.6)
    face = tr(trimesh.creation.box(extents=(0.05, 6.0, 3.0)), 0.14, 0, 6.6)
    blocks = []                                          # affiche sans texte : aplats de couleur, une photo stylisée
    for (y, z, w, h, c) in ((-1.6, 6.9, 2.4, 2.0, (230, 60, 50)), (1.0, 7.3, 3.4, 1.0, (250, 250, 250)), (1.0, 6.3, 3.4, 0.8, (30, 90, 170)),
                            (-1.6, 5.5, 2.4, 0.4, (250, 200, 40))):
        blocks.append(col(tr(trimesh.creation.box(extents=(0.02, w, h)), 0.18, y, z), c))
    save("panneau", {"Mat": col(cat(posts + [frame]), (120, 124, 128)), "Details": cat([col(face, (240, 240, 236))] + blocks)})


def _fronds(top, NF, Lr, droop, base_col, seed, width=0.55, up_range=(-0.1, 0.8)):
    g = np.random.default_rng(seed)
    out = []
    for f in range(NF):
        a = 2 * math.pi * f / NF + g.uniform(-0.2, 0.2)
        up = g.uniform(*up_range)
        L = g.uniform(*Lr)
        n = 6 if not LOD[0] else 3
        verts, faces = [], []
        for i in range(n + 1):
            t = i / n
            dist = L * t
            zz = math.sin(up) * dist - droop * t * t * L / 4
            w = width * math.sin(math.pi * min(1, t * 1.15)) + 0.05
            cx, cy = top[0] + math.cos(a) * dist * math.cos(up), top[1] + math.sin(a) * dist * math.cos(up)
            px, py = -math.sin(a) * w, math.cos(a) * w
            fold = 0.2 * w
            verts += [(cx - px, cy - py, top[2] + zz - fold), (cx, cy, top[2] + zz), (cx + px, cy + py, top[2] + zz - fold)]
            if i:
                b = (i - 1) * 3
                faces += [(b, b + 3, b + 4), (b, b + 4, b + 1), (b + 1, b + 4, b + 5), (b + 1, b + 5, b + 2)]
        m = trimesh.Trimesh(np.array(verts), np.array(faces), process=False)
        out.append(double_side(shade_leaves(m, base_col, 12, seed * 31 + f)))
    return out


# ---------------------------------------------------------------- Washingtonia : très haut stipe fin, jupe de palmes sèches
def washingtonia():
    h = 13.0
    NS = 8 if not LOD[0] else 3
    trunk = []
    for k in range(NS):
        z0, z1 = h * k / NS, h * (k + 1) / NS
        r0 = 0.34 - 0.14 * (k / NS)
        seg = trimesh.creation.cylinder(radius=r0, height=z1 - z0, sections=8 if not LOD[0] else 5)
        tr(seg, 0.12 * (z0 / h) ** 2, 0, (z0 + z1) / 2)
        trunk.append(col(seg, (150, 128, 102) if k % 2 else (138, 116, 92)))
    top = (0.12, 0, h)
    skirt = trimesh.creation.cone(radius=0.75, height=1.8, sections=12 if not LOD[0] else 6)
    rot(skirt, math.pi, (1, 0, 0)); tr(skirt, 0.12, 0, h + 0.1)
    trunk.append(col(skirt, (150, 120, 80)))
    fronds = _fronds(top, 14 if not LOD[0] else 8, (2.0, 2.6), 1.0, (78, 132, 64), 5, width=0.95, up_range=(0.1, 1.1))
    save("washingtonia", {"Tronc": cat(trunk), "Feuilles": cat(fronds)})


# ---------------------------------------------------------------- Phoenix canariensis : stipe épais à écailles, couronne dense (ronds-points)
def phoenix():
    h = 5.0
    NS = 10 if not LOD[0] else 4
    trunk = []
    for k in range(NS):
        z0, z1 = h * k / NS, h * (k + 1) / NS
        seg = trimesh.creation.cylinder(radius=0.5 + 0.05 * math.sin(k), height=z1 - z0, sections=12 if not LOD[0] else 6)
        tr(seg, 0, 0, (z0 + z1) / 2)
        trunk.append(col(seg, (124, 98, 66) if k % 2 else (108, 86, 58)))
        if not LOD[0] and k % 2 == 0:
            for a in np.linspace(0, 2 * math.pi, 6, endpoint=False):     # bases de palmes coupées (« ananas »)
                sc_ = trimesh.creation.box(extents=(0.18, 0.12, 0.2))
                rot(sc_, a, (0, 0, 1)); tr(sc_, math.cos(a) * 0.52, math.sin(a) * 0.52, z0 + 0.25)
                trunk.append(col(sc_, (98, 78, 52)))
    top = (0, 0, h)
    head = col(tr(trimesh.creation.icosphere(subdivisions=1, radius=0.38), 0, 0, h + 0.05), (92, 86, 48))
    fronds = _fronds(top, 22 if not LOD[0] else 10, (3.6, 4.6), 2.2, (66, 112, 48), 9, width=0.7, up_range=(-0.2, 0.95))
    save("phoenix", {"Tronc": cat(trunk + [head]), "Feuilles": cat(fronds)})


# ---------------------------------------------------------------- façades : balcons et ferronnerie (vus sur les photos de Nabeul)
# repère : x le long du mur (centré sur la travée), y vers la rue, z vers le haut ; origine = nu du mur, au niveau du plancher
def _bar(x0, y0, z0, x1, y1, z1, t=0.022):
    m = trimesh.creation.box(extents=(max(abs(x1 - x0), t), max(abs(y1 - y0), t), max(abs(z1 - z0), t)))
    return tr(m, (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)


def _volute(cx, y, cz, r, t=0.014, n=6):
    """petite volute de fer forgé (anneau de barreaux)"""
    out = []
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        out.append(_bar(cx + r * math.cos(a0), y, cz + r * math.sin(a0), cx + r * math.cos(a1), y, cz + r * math.sin(a1), t))
    return out


def balcon_fer():
    W_, D_ = 3.0, 0.85
    if LOD[0]:                                          # version lointaine : dalle + garde-corps plein (12 triangles chacun)
        slab = col(tr(trimesh.creation.box(extents=(W_, D_, 0.14)), 0, D_ / 2, -0.05), (226, 222, 212))
        rail = tr(trimesh.creation.box(extents=(W_, 0.03, 1.0)), 0, D_ - 0.03, 0.5)
        save("balcon_fer", {"Details": slab, "Fer": col(rail, (255, 255, 255))}); return
    slab = col(tr(trimesh.creation.box(extents=(W_, D_, 0.14)), 0, D_ / 2, -0.05), (226, 222, 212))
    nez = col(tr(trimesh.creation.box(extents=(W_ + 0.06, 0.06, 0.06)), 0, D_ + 0.01, -0.1), (210, 206, 196))
    fer = [_bar(-W_ / 2, D_ - 0.03, 0.02, W_ / 2, D_ - 0.03, 0.06, 0.04),            # lisse basse
           _bar(-W_ / 2, D_ - 0.03, 0.98, W_ / 2, D_ - 0.03, 1.02, 0.05)]            # main courante
    for sx in (-1, 1):                                                               # côtés
        fer += [_bar(sx * W_ / 2, 0.02, 0.98, sx * W_ / 2, D_ - 0.03, 1.02, 0.045), _bar(sx * W_ / 2, 0.02, 0.02, sx * W_ / 2, D_ - 0.03, 0.06, 0.035)]
        for yy in np.arange(0.1, D_ - 0.05, 0.13 if not LOD[0] else 0.4):
            fer.append(_bar(sx * W_ / 2, yy, 0.05, sx * W_ / 2, yy, 0.99))
    step = 0.12 if not LOD[0] else 0.36
    for xx in np.arange(-W_ / 2 + 0.06, W_ / 2, step):
        fer.append(_bar(xx, D_ - 0.03, 0.05, xx, D_ - 0.03, 0.99))
    if not LOD[0]:
        for cx in np.arange(-W_ / 2 + 0.3, W_ / 2, 0.6):                           # frise de volutes
            fer += _volute(cx, D_ - 0.03, 0.8, 0.1)
    save("balcon_fer", {"Details": cat([slab, nez]), "Fer": col(cat(fer), (255, 255, 255))})


def eucalyptus():
    """grand eucalyptus (15 m) : tronc clair qui se divise, houppier irrégulier vert-gris"""
    g = np.random.default_rng(21)
    trunk = []
    t = trimesh.creation.cylinder(radius=0.45, height=5.0, sections=10 if not LOD[0] else 6); tr(t, 0, 0, 2.5); trunk.append(col(t, (176, 164, 140)))
    leaves = []
    for k in range(5):
        a = 2 * math.pi * k / 5 + g.uniform(-0.3, 0.3); L = g.uniform(4.5, 6.5)
        br = trimesh.creation.cylinder(radius=0.22, height=L, sections=8 if not LOD[0] else 5)
        rot(br, math.radians(g.uniform(22, 38)), (-math.sin(a), math.cos(a), 0))
        tr(br, math.cos(a) * L * 0.25, math.sin(a) * L * 0.25, 5.0 + L * 0.45); trunk.append(col(br, (184, 172, 148)))
        for j in range(3 if not LOD[0] else 1):
            r_ = g.uniform(2.0, 3.0)
            bl = trimesh.creation.icosphere(subdivisions=1, radius=r_)
            bl.vertices *= [1.0, 1.0, 0.8]
            tr(bl, math.cos(a) * g.uniform(2.5, 4.5) + g.uniform(-1, 1), math.sin(a) * g.uniform(2.5, 4.5) + g.uniform(-1, 1), g.uniform(9.5, 13.5))
            leaves.append(shade_leaves(bl, (88, 120, 70), 16, k * 7 + j))
    save("eucalyptus", {"Tronc": cat(trunk), "Feuilles": cat(leaves)})


def garde_corps():
    """garde-corps seul (3 m) en fer forgé à cœurs et volutes, pour les balcons filants faits sur mesure"""
    W_ = 3.0
    if LOD[0]:
        save("garde_corps", {"Fer": col(tr(trimesh.creation.box(extents=(W_, 0.03, 1.05)), 0, 0, 0.52), (255, 255, 255))}); return
    fer = [_bar(-W_ / 2, 0, 0.0, W_ / 2, 0, 0.05, 0.045), _bar(-W_ / 2, 0, 1.0, W_ / 2, 0, 1.05, 0.055),
           _bar(-W_ / 2, 0, 0.2, W_ / 2, 0, 0.23, 0.03), _bar(-W_ / 2, 0, 0.82, W_ / 2, 0, 0.85, 0.03)]
    for xx in np.arange(-W_ / 2, W_ / 2 + 0.01, 0.75):
        fer.append(_bar(xx, 0, 0, xx, 0, 1.05, 0.05))                       # montants
    step = 0.11 if not LOD[0] else 0.35
    for xx in np.arange(-W_ / 2 + 0.05, W_ / 2, step):
        fer.append(_bar(xx, 0, 0.03, xx, 0, 0.2, 0.018)); fer.append(_bar(xx, 0, 0.85, xx, 0, 1.0, 0.018))
    if not LOD[0]:
        for cx in np.arange(-W_ / 2 + 0.375, W_ / 2, 0.75):                # cœurs et volutes entre les montants
            fer += _volute(cx - 0.11, 0, 0.62, 0.11) + _volute(cx + 0.11, 0, 0.62, 0.11) + _volute(cx, 0, 0.36, 0.13)
            fer.append(_bar(cx, 0, 0.23, cx, 0, 0.82, 0.02))
    save("garde_corps", {"Fer": col(cat(fer), (255, 255, 255))})


def balcon_blanc():
    """balcon à balustres blancs, style des résidences et hôtels de Hammamet / Yasmine"""
    W_, D_ = 3.0, 0.95
    if LOD[0]:
        save("balcon_blanc", {"Details": col(cat([tr(trimesh.creation.box(extents=(W_, D_, 0.16)), 0, D_ / 2, -0.06),
                                                  tr(trimesh.creation.box(extents=(W_, 0.12, 1.0)), 0, D_ - 0.07, 0.5)]), (240, 238, 232))}); return
    parts = [tr(trimesh.creation.box(extents=(W_, D_, 0.16)), 0, D_ / 2, -0.06),
             tr(trimesh.creation.box(extents=(W_ + 0.04, 0.14, 0.08)), 0, D_ - 0.07, 0.95),
             tr(trimesh.creation.box(extents=(W_, 0.16, 0.08)), 0, D_ - 0.08, 0.06)]
    for sx in (-1, 1):
        parts.append(tr(trimesh.creation.box(extents=(0.14, D_, 1.0)), sx * (W_ / 2 - 0.07), D_ / 2, 0.5))
    step = 0.16 if not LOD[0] else 0.45
    for xx in np.arange(-W_ / 2 + 0.22, W_ / 2 - 0.15, step):
        b = trimesh.creation.cylinder(radius=0.045, height=0.82, sections=8 if not LOD[0] else 4)
        parts.append(tr(b, xx, D_ - 0.08, 0.51))
    save("balcon_blanc", {"Details": col(cat(parts), (240, 238, 232))})


def grille_fer():
    """grille de fenêtre en fer forgé : cadre, barreaux, volutes en haut et au milieu (1,15 x 1,45 m)"""
    W_, Hh, y = 1.15, 1.45, 0.07
    if LOD[0]:
        save("grille_fer", {"Fer": col(cat([_bar(-W_ / 2, y, 0, W_ / 2, y, 0.03, 0.035), _bar(-W_ / 2, y, Hh - 0.03, W_ / 2, y, Hh, 0.035),
             _bar(-W_ / 2, y, 0, -W_ / 2 + 0.03, y, Hh, 0.035), _bar(W_ / 2 - 0.03, y, 0, W_ / 2, y, Hh, 0.035),
             _bar(-0.2, y, 0, -0.2, y, Hh, 0.03), _bar(0.2, y, 0, 0.2, y, Hh, 0.03)]), (255, 255, 255))}); return
    fer = [_bar(-W_ / 2, y, 0, W_ / 2, y, 0.03, 0.035), _bar(-W_ / 2, y, Hh - 0.03, W_ / 2, y, Hh, 0.035),
           _bar(-W_ / 2, y, 0, -W_ / 2 + 0.03, y, Hh, 0.035), _bar(W_ / 2 - 0.03, y, 0, W_ / 2, y, Hh, 0.035),
           _bar(-W_ / 2, y, Hh * 0.5, W_ / 2, y, Hh * 0.5 + 0.025, 0.03)]
    for xx in np.arange(-W_ / 2 + 0.13, W_ / 2 - 0.05, 0.13 if not LOD[0] else 0.29):
        fer.append(_bar(xx, y, 0.02, xx, y, Hh - 0.02, 0.018))
    for k in range(0, 7):                                     # pieds-de-biche (attaches au mur)
        pass
    for sx in (-1, 1):
        fer.append(_bar(sx * (W_ / 2 - 0.02), 0, 0.1, sx * (W_ / 2 - 0.02), y, 0.13, 0.03))
        fer.append(_bar(sx * (W_ / 2 - 0.02), 0, Hh - 0.13, sx * (W_ / 2 - 0.02), y, Hh - 0.1, 0.03))
    if not LOD[0]:
        for cx in np.arange(-W_ / 2 + 0.2, W_ / 2 - 0.1, 0.26):
            fer += _volute(cx, y + 0.005, Hh * 0.5 + 0.12, 0.085)
            fer += _volute(cx, y + 0.005, Hh - 0.13, 0.07)
    save("grille_fer", {"Fer": col(cat(fer), (255, 255, 255))})


def grille_simple():
    """grille à barreaux droits (rez-de-chaussée, médina, maisons modestes)"""
    W_, Hh, y = 1.1, 1.4, 0.06
    if LOD[0]:
        save("grille_simple", {"Fer": col(cat([_bar(-W_ / 2, y, 0, W_ / 2, y, 0.03, 0.03), _bar(-W_ / 2, y, Hh - 0.03, W_ / 2, y, Hh, 0.03),
             _bar(-0.3, y, 0, -0.3, y, Hh, 0.025), _bar(0.0, y, 0, 0.0, y, Hh, 0.025), _bar(0.3, y, 0, 0.3, y, Hh, 0.025)]), (255, 255, 255))}); return
    fer = [_bar(-W_ / 2, y, 0, W_ / 2, y, 0.03, 0.03), _bar(-W_ / 2, y, Hh - 0.03, W_ / 2, y, Hh, 0.03),
           _bar(-W_ / 2, y, 0.45, W_ / 2, y, 0.47, 0.025), _bar(-W_ / 2, y, 0.95, W_ / 2, y, 0.97, 0.025)]
    for xx in np.arange(-W_ / 2 + 0.03, W_ / 2, 0.11 if not LOD[0] else 0.27):
        fer.append(_bar(xx, y, 0, xx, y, Hh, 0.02))
    for sx in (-1, 1):
        fer.append(_bar(sx * W_ / 2, 0, 0.1, sx * W_ / 2, y, 0.12, 0.03))
    save("grille_simple", {"Fer": col(cat(fer), (255, 255, 255))})


def main():
    os.makedirs(OUT, exist_ok=True)
    print("Modèles ->", OUT)
    for lod in ("", "_lo"):
        LOD[0] = lod
        palm(); washingtonia(); phoenix(); ficus(); tree(); bush(); araucaria(); car(); lamp2(); olive(); cypress(); pylone(); panneau(); balcon_fer(); balcon_blanc(); grille_fer(); grille_simple(); garde_corps(); eucalyptus()


if __name__ == "__main__":
    main()
