"""
Planches de photos de rue Mapillary, quartier par quartier, avec la position exacte de chaque photo.
C'est l'équivalent d'une découpe de vidéo, mais géolocalisée : Claude peut régler hauteurs, couleurs, commerces
et végétation au bon endroit plutôt que sur toute la ville.

    python tools/planches_mapillary.py --zone nabeul_city            (après une construction ; internet + jeton Mapillary)
    python tools/planches_mapillary.py --zone nabeul_city --par 25   (plus de photos par quartier)

Résultat : planches_mapillary/  (une planche JPG par quartier + index.csv) et planches_mapillary.zip à envoyer à Claude.
Photos Mapillary : licence CC BY-SA 4.0 (auteurs dans index.csv).
"""
import argparse
import csv
import io
import json
import math
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "planches_mapillary")
UA = {"User-Agent": "NabeulCity/1.0 (jeu personnel)"}


def get(url, binary=False):
    for essai in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                d = r.read()
            return d if binary else json.loads(d)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and essai < 4:
                time.sleep(10 * (essai + 1)); continue
            raise


def font(size):
    for f in ("arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except Exception:
            pass
    return ImageFont.load_default()


def in_poly(x, y, poly):
    ins, j = False, len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            ins = not ins
        j = i
    return ins


def points_quartier(q, n, rnd):
    """points d'échantillonnage répartis dans le quartier (contour) ou autour de son centre (rayon 450 m)"""
    pts = []
    if q.get("poly"):
        xs = [p[0] for p in q["poly"]]; ys = [p[1] for p in q["poly"]]
        for _ in range(n * 40):
            x, y = rnd.uniform(min(xs), max(xs)), rnd.uniform(min(ys), max(ys))
            if in_poly(x, y, q["poly"]):
                pts.append((x, y))
            if len(pts) >= n * 3:
                break
    else:
        for _ in range(n * 3):
            a, r = rnd.uniform(0, 2 * math.pi), 450 * math.sqrt(rnd.random())
            pts.append((q["x"] + math.cos(a) * r, q["y"] + math.sin(a) * r))
    return pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zone", default="nabeul_city")
    ap.add_argument("--par", type=int, default=16, help="photos par quartier (16 = planche 4 x 4)")
    a = ap.parse_args()
    sec = json.load(open(os.path.join(ROOT, "config", "secrets.json"), encoding="utf-8"))
    token = sec.get("mapillary_token")
    if not token:
        raise SystemExit("Il faut le jeton Mapillary dans config/secrets.json")
    world = json.load(open(os.path.join(ROOT, "web", "world", a.zone, "world.json"), encoding="utf-8"))
    lon0, lat0 = world["origine_lon_lat"]; K = math.cos(math.radians(lat0))
    to_ll = lambda x, y: (lon0 + x / (111320 * K), lat0 + y / 110574)
    # un quartier par nom (le plus petit contour s'il y en a plusieurs), sans les communes entières
    quartiers = {}
    for q in world.get("quartiers", []):
        if re.search(r"town|city|admin7|locality|localadmin", q.get("niveau", "")):
            continue
        if q["nom"] not in quartiers or q.get("aire", 9e12) < quartiers[q["nom"]].get("aire", 9e12):
            quartiers[q["nom"]] = q
    os.makedirs(OUT, exist_ok=True)
    rnd = random.Random(7)
    f_big, f_small = font(26), font(15)
    rows, vus = [], set()
    print(f"{len(quartiers)} quartiers")
    for nom, q in sorted(quartiers.items()):
        photos = []
        for x, y in points_quartier(q, a.par, rnd):
            if len(photos) >= a.par:
                break
            lon, lat = to_ll(x, y)
            d = 0.0005
            try:
                js = get("https://graph.mapillary.com/images?" + urllib.parse.urlencode({
                    "access_token": token, "bbox": f"{lon - d},{lat - d},{lon + d},{lat + d}", "limit": 3,
                    "fields": "id,thumb_1024_url,computed_geometry,captured_at,compass_angle,creator"}))
            except Exception as e:
                print(f"  {nom} : {e}"); continue
            for im in js.get("data", []):
                if im["id"] in vus or not im.get("thumb_1024_url"):
                    continue
                vus.add(im["id"])
                try:
                    pic = Image.open(io.BytesIO(get(im["thumb_1024_url"], binary=True))).convert("RGB")
                except Exception:
                    continue
                c = (im.get("computed_geometry") or {}).get("coordinates") or [lon, lat]
                date = time.strftime("%Y-%m", time.gmtime(im.get("captured_at", 0) / 1000)) if im.get("captured_at") else "?"
                photos.append((pic, c[1], c[0], date, im))
                break
            time.sleep(0.15)
        if not photos:
            print(f"  {nom} : aucune photo Mapillary"); continue
        cols = 4; rows_n = math.ceil(len(photos) / cols); W_, H_ = 480, 300
        sheet = Image.new("RGB", (cols * W_, rows_n * H_ + 50), (20, 22, 28))
        dr = ImageDraw.Draw(sheet)
        dr.text((12, 10), f"{nom}  ·  {len(photos)} photos Mapillary géolocalisées", fill=(255, 210, 90), font=f_big)
        for k, (pic, la, lo, date, im) in enumerate(photos):
            pic = pic.resize((W_ - 6, int((W_ - 6) * pic.height / pic.width))).crop((0, 0, W_ - 6, H_ - 30))
            x0, y0 = (k % cols) * W_ + 3, 50 + (k // cols) * H_
            sheet.paste(pic, (x0, y0))
            dr.text((x0 + 4, y0 + H_ - 28), f"#{k + 1}  {la:.5f}, {lo:.5f}  ·  {date}  ·  cap {int(im.get('compass_angle') or 0)}°",
                    fill=(230, 230, 230), font=f_small)
            rows.append([nom, k + 1, f"{la:.6f}", f"{lo:.6f}", date, int(im.get("compass_angle") or 0), im["id"],
                         (im.get("creator") or {}).get("username", ""), f"https://www.mapillary.com/app/?pKey={im['id']}"])
        fn = re.sub(r"[^\w\- ]", "", nom).strip()[:50] or "quartier"
        sheet.save(os.path.join(OUT, f"{fn}.jpg"), quality=82)
        print(f"  {nom} : {len(photos)} photos")
    with open(os.path.join(OUT, "index.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["quartier", "n", "lat", "lon", "date", "cap", "id_mapillary", "auteur", "lien"])
        w.writerows(rows)
    zp = os.path.join(ROOT, "planches_mapillary.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in os.listdir(OUT):
            z.write(os.path.join(OUT, f), f"planches_mapillary/{f}")
    print(f"\nTerminé : {zp} ({os.path.getsize(zp) / 1e6:.1f} Mo) — envoie ce fichier à Claude.")


if __name__ == "__main__":
    main()
