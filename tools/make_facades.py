#!/usr/bin/env python3
"""
Nabeul City — bibliothèque de façades (atlas 4 x 4 tuiles de 512 px) -> web/assets/facades/atlas.jpg

Chaque tuile = UNE travée (≈ 3,3 m de large) x UN étage (3,2 m de haut), vue bien de face, raccordable à gauche/droite.
Ordre des tuiles dans l'atlas (ligne par ligne) :
   0-7  : étages (8 styles)                 fichiers sources : etage-1.jpg … etage-8.jpg
   8-9  : rez-de-chaussée, fenêtre          rdc-1.jpg, rdc-2.jpg
   10-11: rez-de-chaussée, porte d'entrée   porte-1.jpg, porte-2.jpg
   12-15: rez-de-chaussée, boutique         boutique-1.jpg … boutique-4.jpg

Si une image du même nom existe dans web/assets/facades/sources/ (par exemple générée par une IA, voir
docs/FACADES_IA.md), elle remplace la tuile dessinée par ce script. Sinon, la tuile est dessinée ici, par programme.

    python tools/make_facades.py
"""
import os
import sys
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "assets", "facades")
SRC = os.path.join(OUT, "sources")
T = 512                      # pixels par tuile
PX = T / 3.3                 # pixels par mètre (horizontal) ; vertical : T / 3.2
PY = T / 3.2
NAMES = [f"etage-{i}" for i in range(1, 9)] + ["rdc-1", "rdc-2", "porte-1", "porte-2"] + [f"boutique-{i}" for i in range(1, 5)]

BLEU = (28, 84, 158)
BLEU2 = (40, 110, 170)
VERT = (40, 105, 80)
FER = (32, 34, 38)
VERRE = (40, 52, 60)


def plaster(tint, seed):
    """enduit à la chaux : grain fin, taches douces, coulures, base légèrement salie (raccordable gauche/droite)"""
    r = np.random.default_rng(seed)
    base = np.ones((T, T, 3)) * np.array(tint) / 255
    low = np.asarray(Image.fromarray((np.tile(r.random((8, 4)), (1, 2)) * 255).astype(np.uint8)).resize((T, T), Image.BICUBIC)) / 255
    grain = r.random((T, T))
    streak = np.repeat(np.asarray(Image.fromarray((r.random((1, 32)) * 255).astype(np.uint8)).resize((T, 1), Image.BICUBIC)) / 255, T, 0)
    shade = 1 - 0.05 * (low - 0.5) - 0.035 * (grain - 0.5) - 0.05 * np.clip(streak - 0.6, 0, 1) * np.linspace(0.3, 1, T)[:, None]
    img = np.clip(base * shade[..., None], 0, 1)
    # bruit très doux : la jointure entre deux travées reste invisible à l'œil
    return Image.fromarray((img * 255).astype(np.uint8))


def rect(d, x0, y0, x1, y1, **kw):
    d.rectangle([x0 * PX, T - y1 * PY, x1 * PX, T - y0 * PY], **kw)


def window(d, cx, y0, w, h, shutters=None, grille=False, open_glass=True, frame=(238, 236, 228), rnd=None):
    x0, x1 = cx - w / 2, cx + w / 2
    rect(d, x0 - 0.12, y0 - 0.12, x1 + 0.12, y0 + h + 0.12, fill=frame)                     # encadrement
    rect(d, x0, y0, x1, y0 + h, fill=VERRE)                                                    # vitre
    rect(d, x0 + 0.05, y0 + h * 0.55, x1 - 0.05, y0 + h - 0.05, fill=(70, 86, 98))             # reflet du ciel
    rect(d, cx - 0.03, y0, cx + 0.03, y0 + h, fill=frame)                                      # meneau
    rect(d, x0 - 0.2, y0 - 0.2, x1 + 0.2, y0 - 0.08, fill=(214, 206, 190))                     # appui
    if grille:
        for gx in np.arange(x0 + 0.12, x1, 0.16):
            rect(d, gx - 0.012, y0, gx + 0.012, y0 + h, fill=FER)
        for gy in (y0 + 0.25, y0 + h - 0.25):
            rect(d, x0, gy - 0.015, x1, gy + 0.015, fill=FER)
    if shutters:
        sw = w / 2 + 0.05
        for sx0 in (x0 - 0.12 - sw, x1 + 0.12):
            rect(d, sx0, y0 - 0.05, sx0 + sw, y0 + h + 0.05, fill=shutters)
            for ly in np.arange(y0 + 0.06, y0 + h, 0.09):                                       # lames des persiennes
                rect(d, sx0 + 0.05, ly, sx0 + sw - 0.05, ly + 0.025, fill=tuple(max(0, c - 28) for c in shutters))


def arch_door(d, cx, w, h, color, studs=True):
    x0, x1 = cx - w / 2, cx + w / 2
    top = h - w / 2
    stone = (214, 196, 160)
    d.rectangle([(x0 - 0.25) * PX, T - (top) * PY, (x1 + 0.25) * PX, T], fill=stone)
    d.pieslice([(x0 - 0.25) * PX, T - (h + 0.25) * PY, (x1 + 0.25) * PX, T - (top - w / 2 - 0.25) * PY], 180, 360, fill=stone)
    d.rectangle([x0 * PX, T - top * PY, x1 * PX, T], fill=color)
    d.pieslice([x0 * PX, T - h * PY, x1 * PX, T - (top - w / 2) * PY], 180, 360, fill=color)
    d.rectangle([(cx - 0.02) * PX, T - top * PY, (cx + 0.02) * PX, T], fill=tuple(max(0, c - 40) for c in color))
    if studs:  # clous noirs en motifs, typiques des portes tunisiennes
        for yy in np.arange(0.35, top - 0.1, 0.3):
            for xx in (x0 + 0.15, x1 - 0.15, cx - 0.25, cx + 0.25):
                d.ellipse([(xx - 0.035) * PX, T - (yy + 0.035) * PY, (xx + 0.035) * PX, T - (yy - 0.035) * PY], fill=FER)
        for k in range(12):  # arc de clous
            a = np.pi * k / 11
            xx, yy = cx - np.cos(a) * (w / 2 - 0.15), top + np.sin(a) * (w / 2 - 0.15)
            d.ellipse([(xx - 0.03) * PX, T - (yy + 0.03) * PY, (xx + 0.03) * PX, T - (yy - 0.03) * PY], fill=FER)


def tile(idx, rnd):
    tints = [(246, 245, 241), (244, 243, 239), (248, 247, 243), (243, 242, 238), (246, 245, 241), (242, 241, 237),
             (245, 244, 240), (243, 243, 240)]   # blancs neutres : la couleur du mur (blanc, crème, sable, ocre) vient du bâtiment
    if idx < 8:                                   # étages
        im = plaster(tints[idx], 100 + idx)
        d = ImageDraw.Draw(im)
        sh = [BLEU, BLEU, None, BLEU2, VERT, BLEU, None, BLEU][idx]
        window(d, 1.65, 0.95, 1.05, 1.35, shutters=sh, grille=idx in (2, 6, 7))
        if idx == 5:                              # petit balcon à garde-corps en fer forgé
            rect(d, 0.75, 0.85, 2.55, 0.95, fill=(205, 198, 184))
            for gx in np.arange(0.8, 2.55, 0.12):
                rect(d, gx - 0.012, 0.95, gx + 0.012, 1.85, fill=FER)
            rect(d, 0.75, 1.85, 2.55, 1.9, fill=FER)
        if idx == 7:                              # long balcon filant en fer forgé noir à volutes, d'un bord à l'autre (raccordable)
            rect(d, 0, 0.82, 3.3, 0.95, fill=(214, 208, 196))
            rect(d, 0, 0.95, 3.3, 1.0, fill=FER); rect(d, 0, 1.78, 3.3, 1.86, fill=FER)
            for gx in np.arange(0.06, 3.3, 0.11):
                rect(d, gx - 0.01, 1.0, gx + 0.01, 1.78, fill=FER)
            for cx in np.arange(0.275, 3.3, 0.55):
                d.ellipse([(cx - 0.12) * PX, T - 1.55 * PY, (cx + 0.12) * PX, T - 1.25 * PY], outline=FER, width=3)
        if idx == 3:                              # climatiseur à côté de la fenêtre (très courant)
            rect(d, 1.3, 0.2, 2.0, 0.7, fill=(232, 232, 228)); rect(d, 1.35, 0.25, 1.95, 0.65, fill=(200, 202, 200))
            for yy in np.arange(0.3, 0.62, 0.05):
                rect(d, 1.37, yy, 1.93, yy + 0.018, fill=(170, 172, 170))
        if idx == 6:                              # câbles électriques le long du mur
            rect(d, 0, 2.7, 3.3, 2.72, fill=(40, 40, 40)); rect(d, 0, 2.62, 3.3, 2.635, fill=(60, 60, 60))
        rect(d, 0, 0, 3.3, 0.06, fill=(226, 220, 208))   # cordon entre étages
        return im
    im = plaster(tints[rnd.randrange(6)], 200 + idx)
    d = ImageDraw.Draw(im)
    rect(d, 0, 0, 3.3, 0.35, fill=(200, 192, 176))      # soubassement
    rect(d, 0, 2.95, 3.3, 2.97, fill=(36, 36, 36))      # câble électrique tendu le long du rez-de-chaussée
    if idx in (8, 9):                                   # coffret de compteur bleu de la STEG
        rect(d, 0.2, 1.2, 0.62, 1.75, fill=(40, 120, 190)); rect(d, 0.25, 1.25, 0.57, 1.7, fill=(60, 140, 205))
    if idx in (8, 9):                                   # rez-de-chaussée : fenêtre grillagée
        window(d, 1.65, 1.0, 1.0, 1.3, shutters=BLEU if idx == 8 else None, grille=True)
    elif idx in (10, 11):                               # porte d'entrée en arc
        if idx == 10:                                   # porte traditionnelle en arc, bois bleu clouté
            arch_door(d, 1.65, 1.25, 2.55, BLEU)
        else:                                           # porte métallique bleue rectangulaire dans un cadre blanc (la plus courante)
            rect(d, 0.95, 0.0, 2.35, 2.45, fill=(236, 234, 228))
            rect(d, 1.08, 0.0, 2.22, 2.32, fill=BLEU2)
            for yy in (0.5, 1.2, 1.9):
                rect(d, 1.15, yy, 2.15, yy + 0.04, fill=(30, 90, 150))
            rect(d, 2.0, 1.0, 2.08, 1.15, fill=(200, 200, 200))
    else:                                               # boutiques
        sign = [(200, 40, 40), (30, 110, 60), (25, 80, 160), (220, 170, 40)][idx - 12]
        if idx in (13, 14):
            rect(d, 0.1, 2.35, 3.2, 2.95, fill=sign)    # bandeau d'enseigne (sans texte)
            rect(d, 0.25, 2.5, 3.05, 2.8, fill=tuple(min(255, c + 40) for c in sign))
        if idx == 12:                                   # rideau métallique bleu baissé (boutique fermée)
            rect(d, 0.3, 0.0, 3.0, 2.45, fill=(236, 234, 228))
            rect(d, 0.42, 0.0, 2.88, 2.35, fill=(30, 70, 150))
            for yy in np.arange(0.05, 2.35, 0.075):
                rect(d, 0.42, yy, 2.88, yy + 0.03, fill=(22, 56, 124))
        elif idx == 13:                                 # auvent jaune en éventail + vitrine
            rect(d, 0.2, 0.0, 3.1, 2.0, fill=VERRE)
            rect(d, 0.3, 0.1, 3.0, 1.0, fill=(120, 96, 70))   # étals
            d.pieslice([0.15 * PX, T - 2.75 * PY, 3.15 * PX, T - 1.45 * PY], 180, 360, fill=(236, 186, 50))
            for k in range(1, 9):
                a = np.pi * k / 9
                d.line([(1.65 * PX, T - 2.1 * PY), ((1.65 - 1.5 * np.cos(a)) * PX, T - (2.1 + 0.65 * np.sin(a)) * PY)], fill=(200, 140, 30), width=3)
        elif idx == 14:                                 # vitrine éclairée
            rect(d, 0.2, 0.0, 3.1, 2.3, fill=(70, 60, 45))
            rect(d, 0.3, 0.1, 3.0, 2.2, fill=(196, 170, 120))
            for yy in (0.7, 1.3, 1.9):
                rect(d, 0.3, yy, 3.0, yy + 0.05, fill=(120, 100, 70))
            rect(d, 1.55, 0.0, 1.75, 2.3, fill=(70, 60, 45))
        elif rnd.random() < 0.5:                        # porte de garage grise (rideau métallique) : très fréquente
            rect(d, 0.3, 0.0, 3.0, 2.45, fill=(236, 234, 228))
            rect(d, 0.42, 0.0, 2.88, 2.35, fill=(150, 152, 150))
            for yy in np.arange(0.05, 2.35, 0.075):
                rect(d, 0.42, yy, 2.88, yy + 0.03, fill=(122, 124, 122))
        else:                                           # épicerie : caisses devant, porte vitrée
            rect(d, 0.2, 0.0, 3.1, 2.3, fill=(60, 66, 70))
            rect(d, 1.2, 0.0, 2.1, 2.2, fill=VERRE)
            for k, c in enumerate([(220, 120, 40), (200, 50, 40), (80, 150, 60), (230, 200, 60)]):
                rect(d, 0.25 + (k % 2) * 0.45, 0.0 + (k // 2) * 0.4, 0.65 + (k % 2) * 0.45, 0.38 + (k // 2) * 0.4, fill=c)
    return im


def main():
    os.makedirs(SRC, exist_ok=True)
    rnd = random.Random(8000)
    atlas = Image.new("RGB", (T * 4, T * 4))
    used = []
    for i, name in enumerate(NAMES):
        src = None
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            f = os.path.join(SRC, name + ext)
            if os.path.exists(f):
                src = f
                break
        if src:
            im = Image.open(src).convert("RGB"); c = min(im.size); im = im.crop(((im.width - c) // 2, (im.height - c) // 2, (im.width + c) // 2, (im.height + c) // 2)).resize((T, T), Image.LANCZOS)
            used.append(f"{name} : image fournie ({os.path.basename(src)})")
        else:
            im = tile(i, rnd).filter(ImageFilter.GaussianBlur(0.6))
            used.append(f"{name} : dessinée par programme")
        atlas.paste(im, ((i % 4) * T, (i // 4) * T))
    atlas.save(os.path.join(OUT, "atlas.jpg"), quality=88)
    # relief des façades (creux des fenêtres, volets en saillie), calculé à partir de l'image : marche aussi avec tes images IA
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from relief import height_from_facade, normal_map
    normal_map(height_from_facade(np.asarray(atlas.convert("RGB"))), strength=5.0, blur=1.0).save(os.path.join(OUT, "atlas_n.jpg"), quality=92)
    print("Atlas ->", os.path.join(OUT, "atlas.jpg"))
    print("\n".join("  " + u for u in used))


if __name__ == "__main__":
    main()
