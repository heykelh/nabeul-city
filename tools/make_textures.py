#!/usr/bin/env python3
"""
Nabeul City — fabrique les textures de détail (procédurales, donc libres de droits) dans web/assets/textures/.

Chaque texture est une carte de DÉTAIL claire et raccordable (tileable) : le jeu la multiplie par la couleur de la
couche (chaux, asphalte…) déjà calculée par le pipeline. Relancer ce script régénère exactement les mêmes images.

    python tools/make_textures.py
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "assets", "textures")
N = 512
rng = np.random.default_rng(8000)


def vnoise(cells, n=N):
    """bruit de valeur raccordable : grille aléatoire cells x cells interpolée (lissée) sur n x n"""
    g = rng.random((cells, cells))
    x = np.arange(n) * cells / n
    i0 = np.floor(x).astype(int)
    f = x - i0
    f = f * f * (3 - 2 * f)
    i1 = (i0 + 1) % cells
    a = g[i0][:, i0] * (1 - f)[None, :] + g[i0][:, i1] * f[None, :]
    b = g[i1][:, i0] * (1 - f)[None, :] + g[i1][:, i1] * f[None, :]
    return a * (1 - f)[:, None] + b * f[:, None]


def fbm(c0, octaves=5, gain=0.5):
    out, amp, tot = np.zeros((N, N)), 1.0, 0.0
    for o in range(octaves):
        c = c0 * 2 ** o
        if c > N:
            break
        out += amp * vnoise(c)
        tot += amp
        amp *= gain
    return out / tot


def save(name, img):
    img = np.clip(img, 0, 1)
    rgb = np.stack([img] * 3, -1) if img.ndim == 2 else img
    Image.fromarray((rgb * 255).astype(np.uint8)).save(os.path.join(OUT, name + ".png"))
    # relief du sol (pavés, galets, enduit…) pour l'éclairage
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from relief import height_from_ground, normal_map
    normal_map(height_from_ground((rgb * 255).astype(np.uint8)), strength=3.0, blur=0.8).save(os.path.join(OUT, name + "_n.png"))
    print("  ", name)


def speckles(density, size, val):
    m = (rng.random((N, N)) < density).astype(float)
    im = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(size))
    return np.asarray(im) / 255.0 * val


def cells(n_pts, jitter=1.0):
    """voronoi raccordable : distance au point le plus proche et identifiant de cellule"""
    pts = rng.random((n_pts, 2)) * N
    yy, xx = np.mgrid[0:N, 0:N]
    best = np.full((N, N), 1e9)
    second = np.full((N, N), 1e9)
    ident = np.zeros((N, N), int)
    for k, (px, py) in enumerate(pts):
        dx = np.abs(xx - px); dx = np.minimum(dx, N - dx)
        dy = np.abs(yy - py); dy = np.minimum(dy, N - dy)
        d = np.sqrt(dx * dx + dy * dy)
        upd = d < best
        second = np.where(upd, best, np.minimum(second, d))
        ident = np.where(upd, k, ident)
        best = np.where(upd, d, best)
    return best, second, ident


def main():
    os.makedirs(OUT, exist_ok=True)
    print("Textures ->", OUT)

    # chaux / enduit : taches douces, grain fin, coulures verticales discrètes
    streak = np.repeat(vnoise(64)[:1, :], N, 0) * 0.5 + vnoise(8) * 0.5
    plaster = 0.9 + 0.06 * (fbm(4) - 0.5) + 0.05 * (rng.random((N, N)) - 0.5) - 0.04 * np.clip(streak - 0.55, 0, 1) * 3
    plaster -= speckles(0.0008, 1.2, 0.6)
    save("chaux", plaster)

    # asphalte : granulats clairs/sombres, plaques d'usure
    asph = 0.78 + 0.12 * (fbm(6) - 0.5) + 0.10 * (rng.random((N, N)) - 0.5)
    asph += speckles(0.02, 0.6, 0.5) - speckles(0.02, 0.6, 0.5) - 0.08 * np.clip(fbm(3) - 0.6, 0, 1) * 4
    save("asphalte", asph)

    # pavés / dalles de trottoir : 4 x 4 dalles, joints sombres, teinte par dalle
    yy, xx = np.mgrid[0:N, 0:N]
    t = N // 4
    tone = rng.random((4, 4))[(yy // t) % 4, (xx // t) % 4]
    gx, gy = (xx % t), (yy % t)
    joint = np.minimum(np.minimum(gx, t - gx), np.minimum(gy, t - gy))
    pav = 0.84 + 0.1 * (tone - 0.5) + 0.06 * (fbm(16) - 0.5) + 0.04 * (rng.random((N, N)) - 0.5)
    pav = np.where(joint < 3, 0.55, pav * np.clip(joint / 6, 0.85, 1))
    save("paves", pav)

    # galets de l'oued : cellules arrondies, sable sombre entre les cailloux
    d1, d2, idt = cells(170)
    peb = np.clip(1 - d1 / 20, 0, 1) ** 0.6
    tone = rng.random(170)[idt]
    edge = np.clip((d2 - d1) / 6, 0, 1)
    gal = np.where(edge > 0.25, 0.75 + 0.25 * peb * (0.7 + 0.5 * tone), 0.58) + 0.05 * (rng.random((N, N)) - 0.5)
    save("galets", gal)

    # terre sableuse : fbm + petits cailloux + traces
    soil = 0.86 + 0.1 * (fbm(5) - 0.5) + 0.06 * (rng.random((N, N)) - 0.5) - speckles(0.004, 1.0, 0.8) + speckles(0.003, 0.8, 0.4)
    save("terre", soil)

    # sable de plage : grain fin + rides du vent
    rip = np.sin((xx + 18 * fbm(3)) / N * 2 * np.pi * 14) * 0.025
    sand = 0.93 + rip + 0.04 * (rng.random((N, N)) - 0.5) + 0.04 * (fbm(6) - 0.5)
    save("sable", sand)

    # herbe : brins (bruit étiré), touffes plus sombres
    blades = np.asarray(Image.fromarray(((rng.random((N, N))) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7))) / 255
    grass = 0.82 + 0.18 * (blades - 0.5) * 2 + 0.12 * (fbm(5) - 0.5)
    save("herbe", grass)

    # toit en béton : taches d'humidité, joints de dalle
    roof = 0.88 + 0.08 * (fbm(4) - 0.5) - 0.07 * np.clip(fbm(3) - 0.62, 0, 1) * 5 + 0.04 * (rng.random((N, N)) - 0.5)
    roof = np.where((xx % (N // 2) < 2) | (yy % (N // 2) < 2), roof - 0.08, roof)
    save("toit", roof)
    print("Terminé.")


if __name__ == "__main__":
    main()
