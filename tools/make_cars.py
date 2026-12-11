"""
Voitures du parc tunisien, modelées par sections (carrosserie lisse, vitres, passages de roue, jantes, phares, plaques).

    python tools/make_cars.py   ->  web/assets/props/car_<modèle>.glb et car_<modèle>_lo.glb

Modèles d'après les ventes et la rue (Kia Picanto, Hyundai i10, Suzuki Celerio, Renault Symbol, Hyundai Accent,
Kia Sportage / Hyundai Tucson, Isuzu D-Max très courant, Peugeot Partner / Renault Kangoo, louage blanc à bande).
Parties lues par le jeu : « Carrosserie » (teinte par voiture), « Vitres », « Details », « Feux » (s'allument la nuit),
« Taxi » (lanterne des taxis jaunes), « Bande » (bande rouge des louages).
"""
import math
import os

import numpy as np
import trimesh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "assets", "props")


def col(m, c):
    m.visual.vertex_colors = np.tile(np.array([*c, 255], np.uint8), (len(m.vertices), 1)); return m


def cat(ms):
    ms = [m for m in ms if m is not None and len(m.faces)]
    return trimesh.util.concatenate(ms) if ms else None


def box(ex, pos, c, rot_z=0.0):
    b = trimesh.creation.box(extents=ex)
    if rot_z:
        b.apply_transform(trimesh.transformations.rotation_matrix(rot_z, (0, 0, 1)))
    b.apply_translation(pos); return col(b, c)


def smooth1d(v, k=3):
    if k <= 1:
        return v
    ker = np.ones(k) / k
    p = np.pad(v, k // 2, mode="edge")
    return np.convolve(p, ker, mode="valid")[:len(v)]


def body_loft(spec, lo):
    """carrosserie : sections transversales le long de la voiture. Retourne (carrosserie, vitres)."""
    L, W = spec["L"], spec["W"]
    NX = 22 if lo else 64
    xs = np.linspace(-L / 2, L / 2, NX)
    kx = [p[0] * L / 2 for p in spec["top"]]
    top = smooth1d(np.interp(xs, kx, [p[1] for p in spec["top"]]), 1 if lo else 5)
    belt = np.interp(xs, kx, [p[1] for p in spec["belt"]]) if isinstance(spec["belt"], list) else np.full(NX, spec["belt"])
    belt = np.minimum(belt, top - 0.02)
    glass_on = np.interp(xs, [p[0] * L / 2 for p in spec["glass"]], [p[1] for p in spec["glass"]])  # 1 = habitacle
    bottom = np.full(NX, spec["clear"])
    r = spec["wheel_r"]
    for xw in spec["wheels_x"]:
        d = np.abs(xs - xw * L / 2)
        arch = np.where(d < r + 0.09, r + 0.02 + np.sqrt(np.maximum(0, (r + 0.09) ** 2 - d ** 2)) * 0.98, 0)
        bottom = np.maximum(bottom, arch)
    endf = np.clip(1 - ((np.abs(xs) - (L / 2 - spec["round"])) / spec["round"]).clip(0) ** 2, 0.62, 1)
    hw = W / 2 * np.sqrt(endf)
    bottom = np.maximum(bottom, spec["clear"] + (1 - np.sqrt(endf)) * 0.25)
    NS = 7 if lo else 13               # points par demi-section (bas -> toit)
    secs = []
    for i in range(NX):
        b, t, bl = bottom[i], top[i], belt[i]
        g = glass_on[i]
        roof_hw = hw[i] * (spec["tumble"] if g > 0.5 else 0.96)
        pts = []
        lower = np.linspace(0, 1, NS // 2 + 1)
        for u in lower:                                 # flanc arrondi (bas de caisse -> ceinture)
            z = b + (bl - b) * u
            bulge = 1 - 0.07 * (1 - math.sin(math.pi * u * 0.9 + 0.1))
            pts.append((hw[i] * bulge, z, 0))
        upper = np.linspace(0, 1, NS - NS // 2)[1:]
        for u in upper:                                 # pavillon / capot
            z = bl + (t - bl) * math.sin(u * math.pi / 2)
            y = hw[i] + (roof_hw * (0.55 if u > 0.92 else 1) - hw[i]) * u
            pts.append((y, z, 1 if g > 0.5 and u < 0.86 else 2))
        crown = (0.0, t + 0.015, pts[-1][2])
        sec = [(-y, z, k) for (y, z, k) in pts] + [crown] + [(y, z, k) for (y, z, k) in reversed(pts)]
        sec.append((sec[0][0], sec[0][1], 0))           # boucle fermée (dessous de caisse)
        secs.append(sec)
    M = len(secs[0])
    V = np.array([(xs[i], y, z) for i in range(NX) for (y, z, _) in secs[i]])
    kind = np.array([k for i in range(NX) for (_, _, k) in secs[i]])
    F_body, F_glass = [], []
    pill = spec.get("pillars", [])
    for i in range(NX - 1):
        for j in range(M - 1):
            a, b_, c, d = i * M + j, i * M + j + 1, (i + 1) * M + j + 1, (i + 1) * M + j
            xm = (xs[i] + xs[i + 1]) / 2
            ks = {kind[a], kind[b_], kind[c], kind[d]}
            side_glass = ks == {1} and not any(abs(xm - p * L / 2) < 0.05 for p in pill)
            wind = (2 in ks and 1 not in ks and glass_on[i] > 0.5 and glass_on[i + 1] > 0.5 and
                    abs(top[i + 1] - top[i]) / (xs[i + 1] - xs[i]) > 0.35)        # pare-brise / lunette (pente forte)
            tgt = F_glass if side_glass or wind else F_body
            tgt += [[a, b_, c], [a, c, d]]
    # bouts fermés : sommets dupliqués (arête vive, pas d'ombrage en V)
    for i in (0, NX - 1):
        base = len(V)
        V = np.vstack([V, V[i * M:(i + 1) * M], [[xs[i], 0, (bottom[i] + top[i]) / 2]]])
        for j in range(M - 1):
            F_body.append([base + M, base + j, base + j + 1])
    def orient(F):
        F = np.array(F)
        c = V[F].mean(1)
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        zc = np.interp(c[:, 0], xs, (bottom + top) / 2)
        out = c - np.column_stack([c[:, 0], np.zeros(len(c)), zc])
        endcap = np.abs(c[:, 0]) > L / 2 - 1e-3
        out[endcap] = np.column_stack([np.sign(c[endcap, 0]), np.zeros(endcap.sum()), np.zeros(endcap.sum())])
        bad = (n * out).sum(1) < 0
        F[bad] = F[bad][:, ::-1]
        return F
    bodym = trimesh.Trimesh(V, orient(F_body), process=False)
    glassm = trimesh.Trimesh(V, orient(F_glass), process=False) if F_glass else None
    for m in (bodym, glassm):
        if m is not None:
            m.remove_unreferenced_vertices()
    # le verre est légèrement en retrait (on voit l'épaisseur de la carrosserie autour)
    if glassm is not None:
        glassm.vertices -= glassm.vertex_normals * 0.006
    return col(bodym, (240, 240, 240)), (col(glassm, (24, 30, 36)) if glassm is not None else None), xs, top, belt, hw, bottom


def wheel(x, y, r, w, lo, rim_c=(178, 180, 186)):
    sec = 10 if lo else 24
    t = trimesh.creation.cylinder(radius=r, height=w, sections=sec)
    t.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
    t.apply_translation((x, y, r))
    parts = [col(t, (22, 22, 24))]
    side = 1 if y > 0 else -1
    rim = trimesh.creation.cylinder(radius=r * 0.62, height=0.02, sections=sec)
    rim.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
    rim.apply_translation((x, y + side * (w / 2 + 0.005), r))
    parts.append(col(rim, rim_c))
    if not lo:
        for k in range(5):                               # rayons de jante
            a = 2 * math.pi * k / 5
            s = box((0.05, 0.02, r * 0.55), (0, 0, 0), (130, 132, 138))
            s.apply_transform(trimesh.transformations.rotation_matrix(a, (0, 1, 0)))
            s.apply_translation((x + math.sin(a) * r * 0.27, y + side * (w / 2 + 0.017), r + math.cos(a) * r * 0.27))
            parts.append(s)
        hub = trimesh.creation.cylinder(radius=r * 0.16, height=0.03, sections=10)
        hub.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
        hub.apply_translation((x, y + side * (w / 2 + 0.02), r)); parts.append(col(hub, (70, 70, 74)))
    return parts


def car_model(name, spec, lo):
    L, W = spec["L"], spec["W"]
    body, glass, xs, top, belt, hw, bottom = body_loft(spec, lo)
    det, feux, extra = [], [], {}
    r = spec["wheel_r"]
    if not spec.get("bogies"):
        for xw in spec["wheels_x"]:
            for sd in (1, -1):
                det += wheel(xw * L / 2, sd * (W / 2 - 0.13), r, 0.2 if L < 7 else 0.28, lo)
    # dessous sombre
    det.append(box((L * 0.86, W * 0.9, 0.06), (0, 0, spec["clear"] + 0.03), (30, 30, 32)))
    zf = lambda xq: float(np.interp(xq, xs, belt))
    hwf = lambda xq: float(np.interp(xq, xs, hw))
    xF, xR = L / 2 - 0.03, -L / 2 + 0.03
    for sd in (1, -1):
        # phares avant (blancs) et feux arrière (rouges)
        feux.append(box((0.05, 0.34, 0.12), (L / 2 + 0.012, sd * (hwf(xF) - 0.22), zf(xF) - 0.07), (250, 248, 236)))
        feux.append(box((0.05, 0.36, 0.15), (-L / 2 - 0.012, sd * (hwf(xR) - 0.2), zf(xR) - 0.04), (200, 30, 28)))
        # rétroviseurs
        xm = spec.get("mirror_x", 0.25) * L / 2
        det.append(box((0.14, 0.16, 0.1), (xm, sd * (hwf(xm) + 0.06), zf(xm) + 0.08), (30, 30, 32)))
        # poignées de portes
        if not lo:
            for xd in spec.get("doors", [0.05, -0.35]):
                det.append(box((0.14, 0.02, 0.03), (xd * L / 2, sd * (hwf(xd * L / 2) - 0.0), zf(xd * L / 2) - 0.08), (60, 60, 64)))
    # calandre, pare-chocs, plaques noires (immatriculation tunisienne : fond noir, inscription blanche)
    det.append(box((0.04, W * 0.42, 0.16), (L / 2 + 0.01, 0, zf(xF) - 0.14), (24, 24, 26)))
    for xx, s in ((L / 2, 1), (-L / 2, -1)):
        det.append(box((0.12, W * 0.86, 0.14), (xx, 0, spec["clear"] + 0.12), (36, 36, 38)))          # pare-chocs
        det.append(box((0.02, 0.52, 0.12), (xx + s * 0.03, 0, spec["clear"] + 0.3), (16, 16, 16)))    # plaque noire
        if not lo:
            det.append(box((0.022, 0.3, 0.03), (xx + s * 0.035, 0, spec["clear"] + 0.3), (236, 236, 236)))
    if spec.get("rails"):
        for sd in (1, -1):
            det.append(box((L * 0.42, 0.04, 0.05), (-0.1, sd * (hwf(0) * spec["tumble"] - 0.1), float(np.interp(0, xs, top)) + 0.04), (40, 40, 42)))
    if spec.get("bed"):                                  # benne de pick-up
        x0b, x1b = -L / 2 + 0.05, spec["bed"] * L / 2
        zb = zf(-L / 4)
        for sd in (1, -1):
            extra.setdefault("Carrosserie", []).append(box((x1b - x0b, 0.06, 0.45), ((x0b + x1b) / 2, sd * (W / 2 - 0.05), zb + 0.2), (240, 240, 240)))
        extra["Carrosserie"].append(box((0.06, W - 0.1, 0.45), (x0b, 0, zb + 0.2), (240, 240, 240)))
        det.append(box((x1b - x0b, W - 0.16, 0.04), ((x0b + x1b) / 2, 0, zb - 0.02), (40, 40, 42)))
    parts = {"Carrosserie": cat([body] + extra.get("Carrosserie", [])), "Details": cat(det), "Feux": cat(feux)}
    if glass is not None:
        parts["Vitres"] = glass
    if spec.get("taxi"):
        zt = float(np.max(top))
        parts["Taxi"] = cat([box((0.5, 0.2, 0.16), (-0.15, 0, zt + 0.09), (250, 250, 244)),
                             box((0.4, 0.21, 0.05), (-0.15, 0, zt + 0.1), (230, 30, 30))])
    if spec.get("stripe"):
        z0 = zf(0) - 0.12 + spec.get("stripe_dz", 0)
        sc_ = spec.get("stripe_color", (200, 28, 30))
        parts["Bande"] = cat([box((L * 0.9, 0.012, spec.get("stripe_h", 0.12)), (0, sd * (hwf(0) + 0.002), z0), sc_) for sd in (1, -1)])
    if spec.get("cargo"):                                # caisse de camion (aluminium)
        x0c, x1c, hc = spec["cargo"]
        parts["Details"] = cat([parts["Details"], box(((x1c - x0c) * L / 2, W * 1.02, hc), ((x0c + x1c) * L / 4, 0, spec["clear"] + 0.55 + hc / 2), (214, 216, 218)),
                                box(((x1c - x0c) * L / 2 + 0.04, W * 1.04, 0.06), ((x0c + x1c) * L / 4, 0, spec["clear"] + 0.55 + hc), (170, 172, 176))])
    if spec.get("bogies"):                               # train : bogies et tampons
        bg = []
        for xb in (-0.36, 0.36):
            bg.append(box((2.6, W * 0.8, 0.7), (xb * L, 0, 0.55), (40, 40, 42)))
            for xw in (-0.8, 0.8):
                for sd in (1, -1):
                    w_ = trimesh.creation.cylinder(radius=0.45, height=0.12, sections=12)
                    w_.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
                    w_.apply_translation((xb * L + xw, sd * 0.72, 0.45)); bg.append(col(w_, (30, 30, 32)))
        parts["Details"] = cat([parts["Details"]] + bg)
    return parts


# x en fraction de la demi-longueur (-1 arrière, +1 avant) ; hauteurs en mètres
SPECS = {
    "citadine": dict(L=3.6, W=1.6, clear=0.16, wheel_r=0.29, wheels_x=[0.66, -0.68], round=0.45, tumble=0.8, belt=0.9,
                     top=[(-1, 0.85), (-0.97, 1.05), (-0.85, 1.4), (-0.6, 1.47), (0.2, 1.48), (0.42, 1.12), (0.7, 0.98), (1, 0.82)],
                     glass=[(-1, 0), (-0.86, 0), (-0.85, 1), (0.4, 1), (0.42, 0), (1, 0)], pillars=[-0.2], mirror_x=0.36,
                     doors=[0.12, -0.32], taxi=True),
    "berline": dict(L=4.4, W=1.72, clear=0.16, wheel_r=0.31, wheels_x=[0.66, -0.62], round=0.5, tumble=0.8, belt=0.92,
                    top=[(-1, 0.88), (-0.95, 1.0), (-0.65, 1.03), (-0.45, 1.38), (-0.2, 1.45), (0.15, 1.45), (0.36, 1.06), (0.7, 0.96), (1, 0.82)],
                    glass=[(-1, 0), (-0.5, 0), (-0.48, 1), (0.34, 1), (0.36, 0), (1, 0)], pillars=[-0.08], mirror_x=0.3,
                    doors=[0.08, -0.3], taxi=True),
    "suv": dict(L=4.5, W=1.85, clear=0.22, wheel_r=0.36, wheels_x=[0.64, -0.64], round=0.5, tumble=0.82, belt=1.06,
                top=[(-1, 1.0), (-0.97, 1.3), (-0.9, 1.6), (-0.6, 1.66), (0.15, 1.66), (0.4, 1.22), (0.7, 1.12), (1, 0.95)],
                glass=[(-1, 0), (-0.9, 0), (-0.88, 1), (0.37, 1), (0.39, 0), (1, 0)], pillars=[-0.12, -0.6], mirror_x=0.33,
                doors=[0.1, -0.3], rails=True),
    "pickup": dict(L=5.2, W=1.85, clear=0.24, wheel_r=0.37, wheels_x=[0.62, -0.58], round=0.35, tumble=0.84, belt=1.08,
                   top=[(-1, 1.05), (-0.06, 1.05), (-0.04, 1.75), (0.2, 1.78), (0.4, 1.3), (0.7, 1.18), (1, 1.0)],
                   belt_note="", glass=[(-1, 0), (-0.05, 0), (-0.03, 1), (0.36, 1), (0.38, 0), (1, 0)], pillars=[0.14],
                   mirror_x=0.36, doors=[0.22, 0.02], bed=-0.06),
    "utilitaire": dict(L=4.3, W=1.8, clear=0.2, wheel_r=0.31, wheels_x=[0.66, -0.66], round=0.4, tumble=0.9, belt=1.0,
                       top=[(-1, 1.0), (-0.98, 1.78), (0.3, 1.82), (0.5, 1.3), (0.75, 1.08), (1, 0.9)],
                       glass=[(-1, 0), (-0.05, 0), (-0.03, 1), (0.48, 1), (0.5, 0), (1, 0)], pillars=[0.22], mirror_x=0.45,
                       doors=[0.3, -0.1]),
    "louage": dict(L=4.95, W=1.9, clear=0.2, wheel_r=0.33, wheels_x=[0.68, -0.62], round=0.4, tumble=0.9, belt=1.05,
                   top=[(-1, 1.05), (-0.98, 1.95), (0.42, 1.98), (0.6, 1.4), (0.8, 1.12), (1, 0.95)],
                   glass=[(-1, 0), (-0.97, 0), (-0.95, 1), (0.58, 1), (0.6, 0), (1, 0)], pillars=[0.3, -0.1, -0.5],
                   mirror_x=0.52, doors=[0.4, -0.05], stripe=True),
    # bus de la SRTG Nabeul : blanc, grande bande bleue, vitres tout du long
    "bus": dict(L=11.0, W=2.5, clear=0.3, wheel_r=0.5, wheels_x=[0.62, -0.5], round=0.35, tumble=0.97, belt=1.35,
                top=[(-1, 3.0), (-0.99, 3.1), (0.98, 3.1), (1, 2.9)], glass=[(-1, 0), (-0.96, 1), (0.99, 1), (1, 0)],
                pillars=[-0.7, -0.4, -0.1, 0.2, 0.5, 0.8], mirror_x=0.98, doors=[0.85, 0.0], stripe=True,
                stripe_color=(30, 80, 170), stripe_h=0.35, stripe_dz=-0.1),
    # petit camion Isuzu NPR à caisse alu
    "camion": dict(L=6.2, W=2.0, clear=0.3, wheel_r=0.42, wheels_x=[0.7, -0.45], round=0.25, tumble=0.9, belt=1.35,
                   top=[(-1, 1.3), (0.38, 1.3), (0.4, 2.35), (0.85, 2.3), (0.9, 1.6), (1, 1.3)],
                   glass=[(-1, 0), (0.43, 0), (0.45, 1), (0.88, 1), (0.9, 0), (1, 0)], pillars=[0.66], mirror_x=0.9,
                   doors=[0.65], cargo=(-0.98, 0.37, 2.0)),
    # Renault 4L : encore là dans les petites rues
    "r4": dict(L=3.66, W=1.5, clear=0.2, wheel_r=0.28, wheels_x=[0.68, -0.66], round=0.3, tumble=0.88, belt=0.92,
               top=[(-1, 0.95), (-0.97, 1.5), (0.35, 1.52), (0.45, 1.08), (1, 0.95)],
               glass=[(-1, 0), (-0.95, 1), (0.43, 1), (0.45, 0), (1, 0)], pillars=[-0.25, 0.05], mirror_x=0.42, doors=[0.2, -0.2]),
    # train SNCFT : locomotive et voiture voyageurs
    "train_loco": dict(L=15.0, W=2.9, clear=1.0, wheel_r=0.45, wheels_x=[], round=0.6, tumble=0.95, belt=2.3,
                       top=[(-1, 3.0), (-0.97, 3.9), (0.85, 3.9), (0.95, 3.2), (1, 2.6)],
                       glass=[(-1, 0), (0.86, 0), (0.88, 1), (0.97, 1), (0.99, 0)], pillars=[], stripe=True,
                       stripe_color=(200, 30, 36), stripe_h=0.5, stripe_dz=-0.3, bogies=True),
    "train_voiture": dict(L=19.0, W=2.9, clear=1.0, wheel_r=0.45, wheels_x=[], round=0.3, tumble=0.95, belt=2.2,
                          top=[(-1, 3.8), (1, 3.8)], glass=[(-1, 0), (-0.85, 1), (0.85, 1), (1, 0)],
                          pillars=[-0.6, -0.4, -0.2, 0.0, 0.2, 0.4, 0.6], stripe=True, stripe_color=(30, 70, 150),
                          stripe_h=0.3, stripe_dz=-0.4, bogies=True),
}


def save(name, parts, lod):
    if name.startswith("train"):
        out_name = f"{name}{lod}"
    else:
        out_name = f"car_{name}{lod}"
    sc = trimesh.Scene()
    for pname, m in parts.items():
        if m is None:
            continue
        m = m.copy()
        m.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, (1, 0, 0)))   # Z en haut -> Y en haut
        sc.add_geometry(m, node_name=pname, geom_name=pname)
    sc.export(os.path.join(OUT, out_name + ".glb"), file_type="glb", include_normals=True)
    print(f"  {out_name:20s} {sum(len(g.faces) for g in sc.geometry.values()):6d} triangles")


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, spec in SPECS.items():
        for lod in ("", "_lo"):
            save(name, car_model(name, spec, lod == "_lo"), lod)


if __name__ == "__main__":
    main()
