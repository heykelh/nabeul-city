"""
Textures des monuments faits sur mesure, dessinées par programme d'après des photos de référence
(les photos elles-mêmes ne sont jamais copiées).

    python tools/make_monuments.py  ->  web/assets/monuments/*.jpg
"""
import os

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "assets", "monuments")


def sidi_achour_fut():
    """fût du minaret de Sidi Achour : carreaux ivoire, cadre brun-gris, colonne de losanges à écriture coufique carrée"""
    W, H = 420, 2600                                  # 4,2 m x 26 m -> 100 px par mètre
    rng = np.random.default_rng(3)
    base = np.ones((H, W, 3)) * np.array([226, 222, 210]) / 255
    base *= (1 - 0.04 * rng.random((H, W)))[..., None]
    im = Image.fromarray((base * 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 20):                          # joints de carreaux
        d.line([(0, y), (W, y)], fill=(212, 208, 196))
    for x in range(0, W, 20):
        d.line([(x, 0), (x, H)], fill=(214, 210, 198))
    brown = (96, 84, 70)
    fw = 46                                            # cadre latéral
    d.rectangle([0, 0, fw, H], fill=brown); d.rectangle([W - fw, 0, W, H], fill=brown)
    d.rectangle([0, 0, W, 22], fill=brown)
    cx = W // 2
    n = 12
    ph = (H - 60) / n
    for i in range(n):
        cy = 40 + ph * (i + 0.5)
        hw, hh = (W - 2 * fw) / 2 - 18, ph / 2 - 6
        st = 12                                        # losange en escalier (carreaux)
        pts = []
        for k in range(int(hh // st) + 1):
            pts.append((cx - k * st * hw / hh, cy - hh + k * st))
        for k in range(int(hh // st), -1, -1):
            pts.append((cx - k * st * hw / hh, cy + hh - k * st))
        for x_, y_ in pts:
            d.rectangle([x_ - 7, y_ - 7, x_ + 7, y_ + 7], fill=brown)
            d.rectangle([2 * cx - x_ - 7, y_ - 7, 2 * cx - x_ + 7, y_ + 7], fill=brown)
        # écriture coufique carrée stylisée : traits verticaux et crochets
        for k, dx in enumerate((-0.45, -0.15, 0.15, 0.45)):
            x_ = cx + dx * hw
            top_ = cy - hh * (0.55 - abs(dx) * 0.6)
            d.rectangle([x_ - 6, top_, x_ + 6, cy + hh * 0.25], fill=brown)
            if k % 2 == 0:
                d.rectangle([x_, cy + hh * 0.25 - 12, x_ + hw * 0.28, cy + hh * 0.25], fill=brown)
        d.rectangle([cx - hw * 0.5, cy + hh * 0.3, cx + hw * 0.5, cy + hh * 0.3 + 11], fill=brown)
        d.rectangle([cx - 5, cy - hh * 0.05, cx + 5, cy + hh * 0.3], fill=brown)
    # fentes de jour, de part et d'autre de chaque losange
    for i in range(n - 1):
        cy = 40 + ph * (i + 1)
        d.rectangle([cx - 5, cy - 14, cx + 5, cy + 14], fill=(40, 36, 34))
    return im


def sidi_achour_base():
    """base du minaret : carreaux de céramique blancs, niche en arc à décor bleu et jaune, bandeau vert"""
    W, H = 420, 450
    im = Image.new("RGB", (W, H), (236, 234, 226))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 15):
        d.line([(0, y), (W, y)], fill=(222, 220, 212))
    for x in range(0, W, 15):
        d.line([(x, 0), (x, H)], fill=(222, 220, 212))
    d.rectangle([0, 0, W, 26], fill=(44, 98, 74))      # bandeau vert en haut
    d.rectangle([0, 26, W, 40], fill=(214, 176, 70))
    x0, x1, y0, y1 = 110, 310, 70, 440                 # niche en arc
    d.rectangle([x0 - 14, (y0 + 100) - 14, x1 + 14, y1], fill=(30, 80, 150))
    d.pieslice([x0 - 14, y0 - 14, x1 + 14, y0 + 200 + 14], 180, 360, fill=(30, 80, 150))
    d.rectangle([x0, y0 + 100, x1, y1], fill=(240, 226, 170))
    d.pieslice([x0, y0, x1, y0 + 200], 180, 360, fill=(240, 226, 170))
    rng = np.random.default_rng(5)
    for _ in range(140):                               # motifs floraux de céramique
        x_, y_ = rng.uniform(x0 + 12, x1 - 12), rng.uniform(y0 + 40, y1 - 10)
        r_ = rng.uniform(4, 9)
        d.ellipse([x_ - r_, y_ - r_, x_ + r_, y_ + r_], fill=[(30, 80, 150), (40, 130, 90), (200, 70, 50), (60, 120, 190)][rng.integers(4)])
    for xs in (20, W - 60):                            # petites plaques d'écriture
        d.rectangle([xs, 120, xs + 40, 400], fill=(250, 248, 240), outline=(30, 80, 150), width=4)
        for yy in range(140, 390, 22):
            d.line([(xs + 8, yy), (xs + 32, yy)], fill=(30, 80, 150), width=3)
    return im


def grande_mosquee_fut():
    """fût du minaret de la Grande Mosquée : brique rouge-brun, encadrements de pierre claire,
    panneaux d'arcatures aveugles et réseau de losanges (sebka), d'après la vidéo"""
    W, H = 380, 2800                                   # 3,8 m x 28 m
    rng = np.random.default_rng(9)
    base = np.ones((H, W, 3)) * np.array([176, 112, 76]) / 255
    base *= (1 - 0.08 * rng.random((H, W)))[..., None]
    im = Image.fromarray((base * 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 9):                            # rangs de briques
        d.line([(0, y), (W, y)], fill=(150, 96, 66))
    stone = (222, 200, 162)
    d.rectangle([0, 0, 22, H], fill=stone); d.rectangle([W - 22, 0, W, H], fill=stone)
    for y0, y1 in ((120, 900), (1000, 1800), (1900, 2650)):
        x0, x1 = 60, W - 60
        d.rectangle([x0 - 10, y0 - 10, x1 + 10, y1 + 10], outline=stone, width=10)
        step = 40                                      # réseau de losanges en relief
        for k in range(-30, 30):
            for sgn in (1, -1):
                xa = (x0 + x1) / 2 + k * step
                d.line([(xa, y0), (xa + sgn * (y1 - y0) * 0.5, y1)], fill=(206, 150, 106), width=5)
        d.rectangle([x0 - 10, y0 - 70, x1 + 10, y0 - 20], fill=stone)
        for xx in range(x0, x1, 45):                   # petites arcatures sous chaque panneau
            d.pieslice([xx, y1 + 18, xx + 38, y1 + 70], 180, 360, fill=(110, 70, 50))
    im = im.crop((0, 0, W, H))
    return im


def main():
    os.makedirs(OUT, exist_ok=True)
    sidi_achour_fut().save(os.path.join(OUT, "sidi_achour_fut.jpg"), quality=88)
    sidi_achour_base().save(os.path.join(OUT, "sidi_achour_base.jpg"), quality=88)
    grande_mosquee_fut().save(os.path.join(OUT, "grande_mosquee_fut.jpg"), quality=88)
    print("textures des monuments ->", OUT)


if __name__ == "__main__":
    main()
