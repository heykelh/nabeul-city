"""
Passants réalistes de Nabeul et Hammamet, fabriqués à partir de MakeHuman (corps, morphologies et squelette CC0).

    python tools/make_people.py        ->  web/assets/people/*.glb  (une dizaine de corps animés : marche + attente)

Chaque fichier contient un corps découpé en zones (tête, torse, bras, jambes…) et tous les vêtements du coin, chacun
dans son propre maillage avec son matériau : le jeu choisit une tenue et des couleurs par passant et cache les zones
de peau recouvertes. Tenues observées à Nabeul et Hammamet : jean / pantalon et t-shirt, polo ou chemise, blouson,
survêtement, hijab avec tunique longue ou jean, jebba et chéchia rouge (anciens), kachabia de laine (hiver),
sefsari crème des femmes âgées.

Données téléchargées au premier lancement depuis le dépôt MakeHuman (github.com/makehumancommunity/makehuman,
fichiers publiés sous CC0) et gardées dans tools/.cache_makehuman/.
"""
import json
import math
import os
import struct
import urllib.request

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "tools", ".cache_makehuman")
OUT = os.path.join(ROOT, "web", "assets", "people")
RAW = "https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/"
DM = 0.1   # MakeHuman travaille en décimètres


def fetch(rel):
    p = os.path.join(CACHE, rel.replace("/", "_"))
    if not os.path.exists(p):
        os.makedirs(CACHE, exist_ok=True)
        with urllib.request.urlopen(RAW + rel, timeout=120) as r:
            open(p, "wb").write(r.read())
    return p


# ------------------------------------------------------------------ données de base
def load_obj():
    V, F, g = [], {}, None
    for l in open(fetch("3dobjs/base.obj")):
        if l.startswith("v "):
            V.append([float(x) for x in l.split()[1:4]])
        elif l.startswith("g "):
            g = l.split()[1]
        elif l.startswith("f "):
            F.setdefault(g, []).append([int(t.split("/")[0]) - 1 for t in l.split()[1:]])
    tri = {}
    for k, fs in F.items():
        t = []
        for f in fs:
            for i in range(1, len(f) - 1):
                t.append([f[0], f[i], f[i + 1]])
        tri[k] = np.array(t, np.int64)
    return np.array(V), tri


_TG = {}


def target(name):
    if name not in _TG:
        try:
            d = [l.split() for l in open(fetch("targets/macrodetails/" + name + ".target")) if l.strip() and not l.startswith("#")]
            _TG[name] = (np.array([int(x[0]) for x in d], np.int64), np.array([[float(v) for v in x[1:4]] for x in d])) if d else None
        except Exception:
            _TG[name] = None
    return _TG[name]


def morph(V0, gender, age, muscle, weight, ethnic):
    """mêmes règles que les « macro » de MakeHuman : âge 25 ans = jeune, 90 = vieux ; muscle et poids de 0 à 1 (0,5 = moyen)"""
    V = V0.copy()
    gw = {"female": 1 - gender, "male": gender}
    old = min(1.0, max(0.0, (age - 25) / 65))
    aw = {"young": 1 - old, "old": old}
    mw = {"minmuscle": max(0, 0.5 - muscle) * 2, "maxmuscle": max(0, muscle - 0.5) * 2}
    mw["averagemuscle"] = 1 - mw["minmuscle"] - mw["maxmuscle"]
    ww = {"minweight": max(0, 0.5 - weight) * 2, "maxweight": max(0, weight - 0.5) * 2}
    ww["averageweight"] = 1 - ww["minweight"] - ww["maxweight"]
    for g, a_ in gw.items():
        for a, b_ in aw.items():
            for m, c_ in mw.items():
                for w, d_ in ww.items():
                    k = a_ * b_ * c_ * d_
                    t = target(f"universal-{g}-{a}-{m}-{w}")
                    if k > 1e-4 and t is not None:
                        V[t[0]] += k * t[1]
            for r, e_ in ethnic.items():
                k = a_ * b_ * e_
                t = target(f"{r}-{g}-{a}")
                if k > 1e-4 and t is not None:
                    V[t[0]] += k * t[1]
    return V


# ------------------------------------------------------------------ squelette simplifié (19 os, assez pour marcher)
KEEP = ["root", "spine04", "spine02", "neck01", "head",
        "clavicle.L", "upperarm01.L", "lowerarm01.L", "wrist.L", "clavicle.R", "upperarm01.R", "lowerarm01.R", "wrist.R",
        "upperleg01.L", "lowerleg01.L", "foot.L", "upperleg01.R", "lowerleg01.R", "foot.R"]


def rig(V):
    sk = json.load(open(fetch("rigs/default.mhskel")))
    wt = json.load(open(fetch("rigs/default_weights.mhw")))["weights"]
    bones = sk["bones"]

    def kept(b):
        while b not in KEEP:
            b = bones[b]["parent"]
        return b
    parent = {b: (kept(bones[b]["parent"]) if bones[b]["parent"] else None) for b in KEEP}
    head = {b: V[sk["joints"][b + "____head"]].mean(0) for b in KEEP}
    W = np.zeros((len(V), len(KEEP)))
    for b, lst in wt.items():
        j = KEEP.index(kept(b))
        for vi, w in lst:
            W[vi, j] += w
    W[W.sum(1) == 0, 0] = 1
    return parent, head, W


# ------------------------------------------------------------------ outils de maillage
def vnormals(V, T):
    n = np.zeros_like(V)
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    for k in range(3):
        np.add.at(n, T[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def sub(T, mask_v=None, mask_f=None):
    m = np.ones(len(T), bool) if mask_f is None else mask_f.copy()
    if mask_v is not None:
        m &= mask_v[T].sum(1) >= 2
    return T[m]


def laplace(Q, T, it=2, lam=0.5):
    """lisse la forme (tissu qui ne colle pas à chaque relief du corps, orteils effacés dans les chaussures)"""
    Q = Q.copy()
    e = np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    ue, cnt_e = np.unique(e, axis=0, return_counts=True)
    be = ue[cnt_e == 1]
    pin = np.zeros(len(Q), bool); pin[be.ravel()] = True      # bords : lissés seulement le long du bord (ourlet net)
    for _ in range(it):
        acc_b = np.zeros_like(Q); cnt_b = np.zeros(len(Q))
        np.add.at(acc_b, be[:, 0], Q[be[:, 1]]); np.add.at(acc_b, be[:, 1], Q[be[:, 0]])
        np.add.at(cnt_b, be[:, 0], 1); np.add.at(cnt_b, be[:, 1], 1)
        ub = cnt_b > 0
        Q[ub] = Q[ub] * 0.5 + 0.5 * acc_b[ub] / cnt_b[ub, None]
        acc = np.zeros_like(Q); cnt = np.zeros(len(Q))
        for a, b in ((0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2)):
            np.add.at(acc, T[:, a], Q[T[:, b]]); np.add.at(cnt, T[:, a], 1)
        u = (cnt > 0) & ~pin
        Q[u] = Q[u] * (1 - lam) + lam * acc[u] / cnt[u, None]
    return Q


def smooth_w(W, T, it=2):
    """adoucit les poids (vêtements amples qui suivent le corps sans se froisser)"""
    for _ in range(it):
        acc = np.zeros_like(W); cnt = np.zeros(len(W))
        for k in range(3):
            for k2 in range(3):
                np.add.at(acc, T[:, k], W[T[:, k2]]); np.add.at(cnt, T[:, k], 1)
        used = cnt > 0
        W = W.copy(); W[used] = acc[used] / cnt[used, None]
    return W


# ------------------------------------------------------------------ écriture glTF binaire (avec peau et animations)
class GLB:
    def __init__(self):
        self.bin = bytearray(); self.views = []; self.acc = []; self.meshes = []; self.mats = []

    def add(self, arr, ctype, typ, normalized=False, target=None, minmax=False):
        a = np.ascontiguousarray(arr)
        while len(self.bin) % 4:
            self.bin += b"\0"
        off = len(self.bin); self.bin += a.tobytes()
        v = {"buffer": 0, "byteOffset": off, "byteLength": a.nbytes}
        if target:
            v["target"] = target
        self.views.append(v)
        acc = {"bufferView": len(self.views) - 1, "componentType": ctype, "count": int(a.shape[0]), "type": typ}
        if normalized:
            acc["normalized"] = True
        if minmax:
            acc["min"] = [float(x) for x in a.min(0)]; acc["max"] = [float(x) for x in a.max(0)]
        self.acc.append(acc)
        return len(self.acc) - 1

    def material(self, name, rgb, rough=0.8, double=False):
        m = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*[c / 255 for c in rgb], 1], "metallicFactor": 0, "roughnessFactor": rough}}
        if double:
            m["doubleSided"] = True
        self.mats.append(m); return len(self.mats) - 1


def write_person(path, V, parts, parent, head, clips):
    """parts : liste de (nom, positions (n,3) en m, triangles, poids (n,19), couleurs (n,3) uint8, matériau (nom, rgb, rugosité))"""
    g = GLB()
    nodes, mesh_nodes = [], []
    joint_nodes = {}
    for b in KEEP:                                      # os : position relative au parent, rotation nulle au repos
        p = head[b] - (head[parent[b]] if parent[b] else 0)
        joint_nodes[b] = len(nodes)
        nodes.append({"name": b, "translation": [float(x) for x in p]})
    for b in KEEP:
        if parent[b]:
            nodes[joint_nodes[parent[b]]].setdefault("children", []).append(joint_nodes[b])
    ibm = np.zeros((len(KEEP), 16), np.float32)
    for i, b in enumerate(KEEP):
        m = np.eye(4); m[:3, 3] = -head[b]
        ibm[i] = m.T.reshape(-1)
    ibm_acc = g.add(ibm, 5126, "MAT4")
    for name, P, T, Wt, C, (mname, rgb, rough) in parts:
        if len(T) == 0:
            continue
        used = np.unique(T); remap = -np.ones(len(P), np.int64); remap[used] = np.arange(len(used))
        P2, T2, W2, C2 = P[used], remap[T], Wt[used], C[used]
        N2 = vnormals(P2, T2)
        idx = np.argsort(-W2, axis=1)[:, :4]
        wv = np.take_along_axis(W2, idx, 1); wv /= np.maximum(wv.sum(1, keepdims=True), 1e-9)
        wq = np.round(wv * 255).astype(np.int32)
        wq[:, 0] += 255 - wq.sum(1)                         # la somme doit faire exactement 255
        prim = {"attributes": {
            "POSITION": g.add(P2.astype(np.float32), 5126, "VEC3", target=34962, minmax=True),
            "NORMAL": g.add(N2.astype(np.float32), 5126, "VEC3", target=34962),
            "COLOR_0": g.add(np.column_stack([C2, np.full(len(C2), 255)]).astype(np.uint8), 5121, "VEC4", normalized=True, target=34962),
            "JOINTS_0": g.add(idx.astype(np.uint8), 5121, "VEC4", target=34962),
            "WEIGHTS_0": g.add(wq.astype(np.uint8), 5121, "VEC4", normalized=True, target=34962)},
            "indices": g.add(T2.astype(np.uint32).reshape(-1), 5125, "SCALAR", target=34963),
            "material": g.material(name, rgb, rough, double=name.startswith(("Robe", "Hijab", "Sefsari", "Kachabia")))}
        g.meshes.append({"name": name, "primitives": [prim]})
        mesh_nodes.append(len(nodes))
        nodes.append({"name": name, "mesh": len(g.meshes) - 1, "skin": 0})
    anims = []
    for cname, dur, keys in clips:                     # keys : {os: (temps, quaternions)} et translation de la racine
        samplers, channels = [], []
        for b, (ts, val, path_) in keys.items():
            ti = g.add(np.array(ts, np.float32).reshape(-1, 1), 5126, "SCALAR", minmax=True)
            vi = g.add(np.array(val, np.float32), 5126, "VEC4" if path_ == "rotation" else "VEC3")
            samplers.append({"input": ti, "output": vi, "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": joint_nodes[b.split("#")[0]], "path": path_}})
        anims.append({"name": cname, "samplers": samplers, "channels": channels})
    gl = {"asset": {"version": "2.0", "generator": "Nabeul City make_people.py (MakeHuman CC0)"},
          "scene": 0, "scenes": [{"nodes": [joint_nodes["root"]] + mesh_nodes}], "nodes": nodes,
          "skins": [{"joints": [joint_nodes[b] for b in KEEP], "inverseBindMatrices": ibm_acc, "skeleton": joint_nodes["root"]}],
          "meshes": g.meshes, "materials": g.mats, "accessors": g.acc, "bufferViews": g.views,
          "buffers": [{"byteLength": len(g.bin)}], "animations": anims}
    js = json.dumps(gl, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    while len(g.bin) % 4:
        g.bin += b"\0"
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(g.bin)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(g.bin), 0x004E4942)); f.write(g.bin)


# ------------------------------------------------------------------ animations (os au repos sans rotation : axes du modèle)
def qaxis(axis, deg):
    a = math.radians(deg) / 2; ax = np.array(axis, float); ax /= np.linalg.norm(ax)
    return np.array([*(ax * math.sin(a)), math.cos(a)])


def qmul(a, b):
    x1, y1, z1, w1 = a; x2, y2, z2, w2 = b
    return np.array([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2])


def qbetween(u, v):
    u = u / np.linalg.norm(u); v = v / np.linalg.norm(v)
    c = np.cross(u, v); d = float(np.dot(u, v))
    q = np.array([*c, 1 + d]); return q / np.linalg.norm(q)


def qrot(q, v):
    qv = np.array([*v, 0]); qc = np.array([-q[0], -q[1], -q[2], q[3]])
    return qmul(qmul(q, qv), qc)[:3]


IDQ = np.array([0, 0, 0, 1.0])


def make_clips(head, gender, age):
    """animations : marche des passants, et pour le héros les mêmes noms que le personnage KayKit
    (Walking_A, Running_A, Jump_Full_Short, coups de poing / pied, Interact, s'asseoir par terre)"""
    arm_down = {}
    for s, sx in (("L", 1), ("R", -1)):
        d = head["wrist." + s] - head["upperarm01." + s]
        arm_down[s] = qbetween(d, np.array([0.13 * sx, -1.0, 0.04]))
    inv = lambda q: np.array([-q[0], -q[1], -q[2], q[3]])
    xs = lambda s: qrot(inv(arm_down[s]), [1, 0, 0])            # axe du coude dans le repère du bras
    calm = min(1.0, max(0.0, (age - 50) / 30))
    root0 = head["root"]

    def pose(t, f):
        """f(t) -> dict os -> quaternion (os absents = repos), plus 'dy' (hauteur des hanches) et 'arms' (rotation des bras)"""
        return f(t)

    def clip(name, dur, n, f, loop=True):
        ts = [dur * i / n for i in range(n + 1)]
        rows = {b: [] for b in KEEP}; rt = []
        for t in ts:
            u = t / dur
            d = f(u)
            for b in KEEP:
                q = d.get(b, IDQ)
                if b.startswith("upperarm01."):
                    q = qmul(q, arm_down[b[-1]])                 # les bras partent toujours « le long du corps »
                if b.startswith("lowerarm01.") and "elbow" + b[-1] in d:
                    q = qaxis(xs(b[-1]), -d["elbow" + b[-1]])
                rows[b].append(q)
            rt.append(root0 + np.array([d.get("dx", 0.0), d.get("dy", 0.0), d.get("dz", 0.0)]))
        k = {b: (ts, rows[b], "rotation") for b in KEEP}
        k["root#t"] = (ts, rt, "translation")
        return (name, dur, k)

    X, Y, Z = [1, 0, 0], [0, 1, 0], [0, 0, 1]

    def gait(A, Bw, knee_max, lean, bob, elbow0, elbow_amp):
        def f(u):
            d = {}
            for s, ph in (("L", 0.0), ("R", 0.5)):
                w = 2 * math.pi * (u + ph)
                fwd = math.sin(w)
                sw = max(0.0, math.cos(w))
                knee = 5 + knee_max * sw ** 2 + 8 * max(0.0, -math.cos(w)) * max(0, -fwd)
                d["upperleg01." + s] = qaxis(X, -A * fwd)
                d["lowerleg01." + s] = qaxis(X, knee)
                d["foot." + s] = qaxis(X, -0.35 * knee + 9 * fwd - 14 * max(0.0, -fwd) * max(0.0, math.sin(w + 0.6)))   # attaque du talon, poussée des orteils
                d["upperarm01." + s] = qmul(qaxis(X, Bw * math.sin(w - 0.25)), qaxis([0, 0, 1], (4 if s == "L" else -4)))   # léger retard du bras
                d["elbow" + s] = elbow0 + elbow_amp * max(0.0, -fwd)
            w = 2 * math.pi * u; fl = math.sin(w)
            d["root"] = qmul(qaxis(Y, 5 * fl), qaxis(Z, 2.0 * math.cos(2 * w)))
            d["spine04"] = qaxis(Y, -2.5 * fl)
            d["spine02"] = qmul(qaxis(Y, -4.5 * fl), qaxis(X, lean))
            d["neck01"] = qaxis(Y, 3 * fl)
            d["head"] = qaxis(X, -2 - lean * 0.5)
            d["dy"] = -bob * math.cos(2 * w) - bob * 0.5
            return d
        return f

    def idle(u, sit=False):
        w = 2 * math.pi * u
        d = {"upperarm01.L": qaxis(X, 2 * math.sin(w)), "upperarm01.R": qaxis(X, 2 * math.sin(w)), "elbowL": 10, "elbowR": 10,
             "root": qaxis(Z, 1.5 * math.sin(w)), "spine04": qaxis(X, 1.2 * math.sin(2 * w)),
             "spine02": qaxis(X, 1.5 * math.sin(2 * w) + 4 * calm), "neck01": qaxis(Y, 18 * math.sin(w * 0.5)), "head": qaxis(X, -2),
             "dx": 0.012 * math.sin(w), "dy": 0.003 * math.sin(2 * w)}
        return d

    def sit_pose(k):            # k = 0 debout -> 1 assis en tailleur
        e = 0.5 - 0.5 * math.cos(math.pi * min(1, max(0, k)))
        d = {}
        for s, sg in (("L", 1), ("R", -1)):
            d["upperleg01." + s] = qmul(qaxis(Z, sg * 38 * e), qaxis(X, -88 * e))
            d["lowerleg01." + s] = qmul(qaxis(Y, -sg * 25 * e), qaxis(X, 140 * e))
            d["foot." + s] = qaxis(X, -20 * e)
            d["upperarm01." + s] = qaxis(X, -25 * e)
            d["elbow" + s] = 10 + 55 * e
        d["spine02"] = qaxis(X, 8 * e)
        d["dy"] = -(root0[1] - 0.17) * e
        d["dz"] = -0.05 * e
        return d

    def jump(u):
        if u < 0.22:   c = u / 0.22; crouch, air = c, 0.0
        elif u < 0.3:  crouch, air = 1 - (u - 0.22) / 0.08, 0.0
        elif u < 0.75: crouch, air = 0.0, math.sin(math.pi * (u - 0.3) / 0.45)
        elif u < 0.88: crouch, air = (u - 0.75) / 0.13, 0.0
        else:          crouch, air = 1 - (u - 0.88) / 0.12, 0.0
        d = {}
        for s in ("L", "R"):
            d["upperleg01." + s] = qaxis(X, -35 * crouch - 40 * air)
            d["lowerleg01." + s] = qaxis(X, 60 * crouch + 75 * air)
            d["foot." + s] = qaxis(X, -25 * crouch)
            d["upperarm01." + s] = qaxis(X, 30 * crouch - 70 * air)
            d["elbow" + s] = 20 + 30 * air
        d["spine02"] = qaxis(X, 15 * crouch)
        d["dy"] = -0.22 * crouch
        return d

    def punch(u):
        k = math.sin(math.pi * min(1, u / 0.7)) if u < 0.7 else 0.0
        return {"upperarm01.R": qaxis(X, -82 * k), "elbowR": 95 - 85 * k, "upperarm01.L": qaxis(X, -40), "elbowL": 110,
                "spine02": qaxis(Y, 25 * k), "spine04": qaxis(Y, 10 * k), "root": qaxis(Y, 8 * k),
                "upperleg01.L": qaxis(X, -10), "lowerleg01.L": qaxis(X, 12), "lowerleg01.R": qaxis(X, 10)}

    def kick(u):
        k = math.sin(math.pi * min(1, u / 0.75)) if u < 0.75 else 0.0
        ext = max(0.0, math.sin(math.pi * min(1, max(0, (u - 0.15) / 0.45))))
        return {"upperleg01.R": qaxis(X, -85 * k), "lowerleg01.R": qaxis(X, 100 * k * (1 - ext) + 10),
                "spine02": qaxis(X, -12 * k), "upperarm01.L": qaxis(X, -30 * k), "upperarm01.R": qaxis(X, 25 * k),
                "elbowL": 80, "elbowR": 60, "lowerleg01.L": qaxis(X, 10 * k)}

    def interact(u):
        k = math.sin(math.pi * u)
        return {"upperarm01.R": qaxis(X, -55 * k), "elbowR": 25 - 10 * k, "spine02": qaxis(X, 10 * k), "head": qaxis(X, 12 * k),
                "elbowL": 10}

    calmw = gait(22 - 7 * calm, 15 - 7 * calm, 52 * (1 - 0.3 * calm), 3 + 6 * calm, 0.022 * (1 - 0.4 * calm), 14, 8)
    return [clip("Walk", 1.0, 24, calmw),
            clip("Idle", 4.0, 30, idle),
            clip("Walking_A", 0.66, 20, gait(27, 20, 58, 4, 0.026, 14, 10)),
            clip("Running_A", 0.44, 16, gait(42, 34, 105, 13, 0.05, 80, 15)),
            clip("Jump_Full_Short", 1.15, 24, jump),
            clip("Unarmed_Melee_Attack_Punch_A", 0.75, 16, punch),
            clip("Unarmed_Melee_Attack_Kick", 0.9, 18, kick),
            clip("Interact", 1.1, 16, interact),
            clip("Sit_Floor_Down", 1.0, 16, sit_pose),
            clip("Sit_Floor_Idle", 4.0, 16, lambda u: {**sit_pose(1), "neck01": qaxis(Y, 15 * math.sin(2 * math.pi * u)),
                                                         "spine02": qaxis(X, 8 + 1.5 * math.sin(4 * math.pi * u))}),
            clip("Sit_Floor_StandUp", 1.0, 16, lambda u: sit_pose(1 - u))]


# ------------------------------------------------------------------ personnages
PEOPLE = [   # nom, genre (0 femme, 1 homme), âge, muscle, poids, origines (MakeHuman), taille (m)
    ("homme_jeune", 1.0, 24, 0.62, 0.45, {"caucasian": 0.72, "african": 0.18, "asian": 0.10}, 1.76),
    ("homme_sportif", 1.0, 30, 0.80, 0.50, {"caucasian": 0.65, "african": 0.25, "asian": 0.10}, 1.80),
    ("homme_mur", 1.0, 45, 0.50, 0.68, {"caucasian": 0.70, "african": 0.20, "asian": 0.10}, 1.73),
    ("homme_age", 1.0, 70, 0.40, 0.55, {"caucasian": 0.68, "african": 0.22, "asian": 0.10}, 1.70),
    ("ado", 0.92, 17, 0.50, 0.38, {"caucasian": 0.70, "african": 0.20, "asian": 0.10}, 1.68),
    ("femme_jeune", 0.0, 24, 0.45, 0.48, {"caucasian": 0.75, "african": 0.15, "asian": 0.10}, 1.63),
    ("femme_mure", 0.0, 42, 0.40, 0.70, {"caucasian": 0.70, "african": 0.20, "asian": 0.10}, 1.60),
    ("femme_agee", 0.0, 68, 0.35, 0.62, {"caucasian": 0.68, "african": 0.22, "asian": 0.10}, 1.56),
    ("femme_mince", 0.0, 30, 0.45, 0.30, {"caucasian": 0.72, "african": 0.18, "asian": 0.10}, 1.66),
    ("homme_grand", 1.0, 35, 0.55, 0.40, {"caucasian": 0.66, "african": 0.24, "asian": 0.10}, 1.86),
    ("homme_rond", 1.0, 50, 0.40, 0.90, {"caucasian": 0.72, "african": 0.18, "asian": 0.10}, 1.72),
    ("vieil_homme_mince", 1.0, 78, 0.30, 0.35, {"caucasian": 0.70, "african": 0.20, "asian": 0.10}, 1.66),
    ("femme_ronde", 0.0, 50, 0.40, 0.85, {"caucasian": 0.70, "african": 0.20, "asian": 0.10}, 1.60),
    ("jeune_femme_sportive", 0.0, 22, 0.62, 0.40, {"caucasian": 0.74, "african": 0.16, "asian": 0.10}, 1.68),
]


def build(V0, T, spec):
    name, gender, age, muscle, weight, eth, height = spec
    V = morph(V0, gender, age, muscle, weight, eth)
    parent, head, W = rig(V)
    body = T["body"]
    ymin = V[np.unique(body)][:, 1].min()
    scale = height / ((V[np.unique(body)][:, 1].max() - ymin) * DM)
    P = (V - np.array([0, ymin, 0])) * DM * scale      # en mètres, pieds au sol
    hd = {b: (head[b] - np.array([0, ymin, 0])) * DM * scale for b in KEEP}
    J = {b: i for i, b in enumerate(KEEP)}
    dom = np.argmax(W, 1)
    nb = vnormals(P, body)
    white = np.full((len(P), 3), 255, np.uint8)
    yb = lambda b: hd[b][1]
    waist = yb("spine04") - 0.02
    crotch = yb("upperleg01.L") - 0.06
    neck = yb("neck01")
    # zones du corps (une zone = un maillage, cachée quand un vêtement la couvre)
    zone = np.full(len(P), "Torse", object)
    for b, z in (("head", "Tete"), ("neck01", "Tete"), ("upperarm01", "BrasHaut"), ("lowerarm01", "AvantBras"),
                 ("wrist", "Mains"), ("upperleg01", "Cuisses"), ("lowerleg01", "Mollets"), ("foot", "Pieds")):
        for s in ("", ".L", ".R"):
            if b + s in J:
                zone[dom == J[b + s]] = z
    zone[(zone == "Torse") & (P[:, 1] < waist)] = "Bassin"
    # repères du visage pris sur les yeux (l'os « head » part de la nuque)
    eyev = np.unique(np.concatenate([T["helper-l-eye"].ravel(), T["helper-r-eye"].ravel()]))
    ey, ez = P[eyev][:, 1].mean(), P[eyev][:, 2].mean()
    hc = np.array([0.0, ey, ez])
    fx, fy, fz = P[:, 0], P[:, 1] - ey, P[:, 2] - ez
    face = (zone == "Tete") & (fz > -0.045) & ((fx / 0.066) ** 2 + ((fy + 0.03) / 0.098) ** 2 < 1)
    col = white.copy()
    lips = face & (np.abs(fx) < 0.025) & (fy > -0.088) & (fy < -0.06) & (fz > -0.02)
    col[lips] = (196, 132, 128)
    brows = face & (np.abs(fx) > 0.01) & (np.abs(fx) < 0.05) & (fy > 0.012) & (fy < 0.026) & (fz > -0.03)
    col[brows] = (70, 52, 44)
    parts = []
    for z in ("Tete", "Torse", "Bassin", "BrasHaut", "AvantBras", "Mains", "Cuisses", "Mollets", "Pieds"):
        mz = zone == z
        parts.append(("Peau_" + z, P, body[mz[body].sum(1) >= 2], W, col, ("Peau", (255, 255, 255), 0.55)))
    # yeux
    for s in ("l", "r"):
        e = T[f"helper-{s}-eye"]; ev = np.unique(e)
        ec = np.full((len(P), 3), 245, np.uint8)
        front = P[ev][:, 2].max()
        ec[ev[P[ev][:, 2] > front - 0.0035]] = (52, 34, 24)
        ec[ev[P[ev][:, 2] > front - 0.0012]] = (10, 8, 8)
        parts.append((f"Yeux_{s}", P, e, W, ec, ("Yeux", (255, 255, 255), 0.15)))

    def shell(mask_f, tri, off, rgb_mat, name_, colfn=None, wsmooth=0, rough=0.85, lap=0):
        t_ = tri[mask_f]
        if not len(t_):
            return
        n_ = vnormals(P, t_)
        Q = P + n_ * off
        if lap:
            Q = laplace(Q, t_, lap)
            Q = Q + vnormals(Q, t_) * off * 0.35       # le lissage rétrécit un peu : on regonfle
        Wq = smooth_w(W, t_, wsmooth) if wsmooth else W
        c_ = white.copy() if colfn is None else colfn(Q)
        parts.append((name_, Q, t_, Wq, c_, (name_.split("_")[0], rgb_mat, rough)))

    tights = T["helper-tights"]
    tz = zone[tights]
    tz_major = np.array([max(set(r), key=list(r).count) for r in tz])
    ty = P[tights][:, :, 1].mean(1)
    # distance le long du bras (0 épaule, 1 poignet) pour couper les manches
    def along_arm(Pts):
        out = np.zeros(len(Pts))
        for s, sx in (("L", 1), ("R", -1)):
            a, b = hd["upperarm01." + s], hd["wrist." + s]
            d = b - a
            t_ = ((Pts - a) @ d) / (d @ d)
            side = (Pts[:, 0] * sx) > 0
            out[side] = t_[side]
        return out
    tarm = along_arm(P[tights].mean(1))
    armf = np.isin(tz_major, ["BrasHaut", "AvantBras", "Mains"])
    ankle = hd["foot.L"][1] + 0.06
    hem = min(crotch + 0.13, waist - 0.02)                # bas du t-shirt, vers le haut des hanches
    legs = ~armf & (ty < waist + 0.07) & (ty > ankle)
    col_y = neck - 0.005                                  # encolure
    top_ = lambda y0, sl, c=0.0: ((~armf & (ty > y0)) | (armf & (tarm < sl))) & (ty < col_y + c)
    # pantalon (jean, toile, survêtement) jusqu'à la cheville
    shell(legs, tights, 0.010, (60, 80, 120), "Pantalon", lap=3)
    # t-shirt / polo : manches courtes ; chemise / pull : manches longues ; blouson : plus épais, aux hanches
    shell(top_(hem, 0.36), tights, 0.017, (230, 230, 230), "Haut_court", lap=2)
    shell(top_(hem - 0.02, 0.93), tights, 0.018, (230, 230, 230), "Haut_long", lap=2)
    shell(top_(crotch + 0.06, 0.95, 0.03), tights, 0.026, (40, 40, 44), "Blouson", rough=0.6, lap=3)
    # robe longue / jebba / jupe longue (helper-skirt de MakeHuman), poids lissés pour qu'elle suive les deux jambes
    sk = T["helper-skirt"]
    shell(np.ones(len(sk), bool), sk, 0.014, (240, 236, 226), "Robe", wsmooth=4, lap=2)
    shell(np.ones(len(sk), bool), sk, 0.03, (120, 92, 64), "Kachabia_bas", wsmooth=4, rough=0.95)
    shell(top_(crotch - 0.05, 0.9, 0.02), tights, 0.032, (120, 92, 64), "Kachabia_haut", rough=0.95, lap=3)
    # chaussures : enveloppe lisse de chaque pied (pas d'orteils), attachée à l'os du pied
    from scipy.spatial import ConvexHull
    shoeP, shoeT, shoeW = [], [], []
    for sd in ("L", "R"):
        fv = np.where((zone == "Pieds") & (np.sign(P[:, 0]) == (1 if sd == "L" else -1)) & (P[:, 1] < hd["foot." + sd][1] + 0.035))[0]
        if len(fv) < 8:
            continue
        pts = P[fv].copy(); c0 = pts.mean(0)
        hull = ConvexHull(pts)
        hv = pts[hull.vertices]; remap = {v: i for i, v in enumerate(hull.vertices)}
        tri = np.array([[remap[a], remap[b], remap[c]] for a, b, c in hull.simplices])
        for k, (a, b, c) in enumerate(tri):              # triangles orientés vers l'extérieur
            if np.dot(np.cross(hv[b] - hv[a], hv[c] - hv[a]), hv[a] - c0) < 0:
                tri[k] = [a, c, b]
        hv = c0 + (hv - c0) * np.array([1.12, 1.0, 1.06]) + np.array([0, 0.004, 0])
        hv[:, 1] = np.maximum(hv[:, 1], 0.0)
        w_ = np.zeros((len(hv), len(KEEP))); w_[:, J["foot." + sd]] = 1
        shoeT.append(tri + sum(len(x) for x in shoeP)); shoeP.append(hv); shoeW.append(w_)
    if shoeP:
        SP = np.vstack(shoeP)
        parts.append(("Chaussures", SP, np.vstack(shoeT), np.vstack(shoeW), np.full((len(SP), 3), 255, np.uint8), ("Chaussures", (40, 40, 40), 0.45)))
    # cheveux courts (homme) : crâne au-dessus de la ligne frontale et nuque
    ear = (np.abs(fx) > 0.064) & (fy < 0.0)
    hair_m = (zone == "Tete") & ~face & ~ear & ((fy > 0.035) | ((fz < -0.06) & (fy > -0.07)))
    shell(hair_m[body].sum(1) >= 2, body, 0.011, (28, 22, 18), "Cheveux_courts", rough=0.75, lap=2)
    # cheveux longs (femme sans voile) : helper-hair de MakeHuman
    shell(np.ones(len(T["helper-hair"]), bool), T["helper-hair"], 0.004, (28, 22, 18), "Cheveux_longs", rough=0.7)
    # barbe et moustache (zone basse du visage)
    beard = (zone == "Tete") & ~lips & (fz > -0.075) & (fy < -0.045) & (fy > -0.14) & ~((np.abs(fx) < 0.02) & (fy > -0.06))
    shell(beard[body].sum(1) >= 3, body, 0.003, (30, 24, 20), "Barbe", rough=0.9)
    # hijab : tête et cou sauf le visage, et retombée sur les épaules
    face_h = (zone == "Tete") & (fz > -0.03) & ((fx / 0.056) ** 2 + ((fy + 0.032) / 0.088) ** 2 < 1)   # ovale serré
    hij = ((zone == "Tete") & ~face_h) | ((zone == "Torse") & (P[:, 1] > neck - 0.11) & (np.abs(P[:, 0]) < 0.17))
    shell(hij[body].sum(1) >= 2, body, 0.032, (60, 60, 90), "Hijab", wsmooth=2, rough=0.9, lap=9)
    # sefsari : grand voile crème qui couvre la tête et les épaules (porté avec la robe)
    sef = ((zone == "Tete") & ~face_h) | ((zone == "Torse") & (P[:, 1] > waist)) | ((zone == "BrasHaut"))
    shell(sef[body].sum(1) >= 2, body, 0.042, (238, 230, 210), "Sefsari", wsmooth=3, rough=0.95, lap=10)
    # chéchia rouge : feutre tronconique posé sur le crâne
    top = P[np.unique(body)][:, 1].max()
    nsec = 18
    ring_b = [(0.086 * math.cos(a), top - 0.045, ez - 0.075 + 0.092 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, nsec, endpoint=False)]
    ring_t = [(0.078 * math.cos(a), top + 0.035, ez - 0.075 + 0.082 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, nsec, endpoint=False)]
    cv = np.array(ring_b + ring_t + [(0.0, top + 0.036, ez - 0.075)])
    ct = []
    for i in range(nsec):
        j = (i + 1) % nsec
        ct += [[i, nsec + j, j], [i, nsec + i, nsec + j], [nsec + i, 2 * nsec, nsec + j]]
    ct = np.array(ct)
    cw = np.zeros((len(cv), len(KEEP))); cw[:, J["head"]] = 1
    parts.append(("Chechia", cv, ct, cw, np.full((len(cv), 3), 255, np.uint8), ("Chechia", (176, 28, 32), 0.9)))
    hz = ez - 0.075                                       # centre du crâne (profondeur)

    def rigid(name_, mesh, bone, rgb, rough=0.8):
        w_ = np.zeros((len(mesh.vertices), len(KEEP))); w_[:, J[bone]] = 1
        parts.append((name_, np.array(mesh.vertices), np.array(mesh.faces), w_, np.full((len(mesh.vertices), 3), 255, np.uint8), (name_, rgb, rough)))
    import trimesh as _tm
    # casquette : calotte + visière
    cap = _tm.creation.icosphere(subdivisions=2, radius=0.098); cap.vertices[:, 1] = np.maximum(cap.vertices[:, 1], -0.005)
    cap.vertices *= [1.0, 0.75, 1.06]; cap.apply_translation([0, top - 0.06, hz])
    vis = _tm.creation.box(extents=(0.17, 0.012, 0.09)); vis.apply_translation([0, top - 0.06, hz + 0.135])
    rigid("Casquette", _tm.util.concatenate([cap, vis]), "head", (30, 40, 70), 0.85)
    # lunettes de soleil
    l1 = _tm.creation.box(extents=(0.05, 0.034, 0.008)); l1.apply_translation([-0.032, ey, ez + 0.07])
    l2 = _tm.creation.box(extents=(0.05, 0.034, 0.008)); l2.apply_translation([0.032, ey, ez + 0.07])
    br_ = _tm.creation.box(extents=(0.14, 0.006, 0.006)); br_.apply_translation([0, ey + 0.012, ez + 0.07])
    rigid("Lunettes", _tm.util.concatenate([l1, l2, br_]), "head", (16, 16, 18), 0.15)
    # mdhalla : grand chapeau de paille des anciens
    cone = _tm.creation.cone(radius=0.12, height=0.13, sections=16); cone.apply_translation([0, top - 0.04, hz])
    brim = _tm.creation.cylinder(radius=0.27, height=0.012, sections=20); brim.apply_translation([0, top - 0.035, hz])
    rigid("Mdhalla", _tm.util.concatenate([cone, brim]), "head", (214, 186, 128), 0.95)
    # sac en bandoulière (sur la hanche)
    sac = _tm.creation.box(extents=(0.07, 0.22, 0.26)); sac.apply_translation([hd["upperleg01.R"][0] - 0.11, waist - 0.12, hd["root"][2] + 0.02])
    rigid("Sac", sac, "root", (90, 52, 36), 0.6)
    clips = make_clips(hd, gender, age)
    write_person(os.path.join(OUT, name + ".glb"), P, parts, parent, hd, clips)
    print(f"  {name:14s} {sum(len(p[2]) for p in parts):6d} triangles, {os.path.getsize(os.path.join(OUT, name + '.glb')) / 1e6:.1f} Mo")


def gltfpack():
    import shutil
    for c in (os.path.join(ROOT, "node_modules", ".bin", "gltfpack.cmd"), os.path.join(ROOT, "node_modules", ".bin", "gltfpack"), shutil.which("gltfpack")):
        if c and os.path.exists(c):
            return c
    return None


def main():
    os.makedirs(OUT, exist_ok=True)
    print("MakeHuman (CC0) ->", OUT)
    V0, T = load_obj()
    for spec in PEOPLE:
        build(V0, T, spec)
    gp = gltfpack()
    if gp:                                              # compression meshopt : environ 6 fois plus léger
        import subprocess
        for spec in PEOPLE:
            f = os.path.join(OUT, spec[0] + ".glb")
            # -si 0.35 : maillages simplifiés à environ 35 % (bien plus fluide sur une carte graphique Intel)
            subprocess.run([gp, "-i", f, "-o", f + ".tmp.glb", "-cc", "-kn", "-km", "-si", "0.35"], check=False, capture_output=True)
            if os.path.exists(f + ".tmp.glb"):
                os.replace(f + ".tmp.glb", f)
        print("  compressés avec gltfpack")
    json.dump({"personnes": [p[0] for p in PEOPLE], "licence": "MakeHuman CC0 (corps, morphologies, squelette)"},
              open(os.path.join(OUT, "index.json"), "w"), ensure_ascii=False)


if __name__ == "__main__":
    main()
