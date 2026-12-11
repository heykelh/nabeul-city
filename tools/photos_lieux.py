"""
Photos réelles des lieux importants (mosquées, monuments, musées, places, plages…), affichées dans le jeu quand on
s'en approche, avec le nom de l'auteur et la licence. Seules des photos à licence libre sont prises :
  1. Wikimedia Commons (photos géolocalisées autour du lieu, licences CC / domaine public) ;
  2. sinon Mapillary (photos de rue, CC BY-SA 4.0), avec ton jeton.

    python tools/photos_lieux.py --zone nabeul_city      (après la construction de la carte ; internet requis)

Résultat : web/assets/lieux/*.jpg et web/assets/lieux/index.json. Recharge le jeu (Ctrl+F5), rien à reconstruire.
"""
import argparse
import html
import json
import math
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "assets", "lieux")
UA = {"User-Agent": "NabeulCity/1.0 (jeu personnel ; github.com/heykelh)"}
# priorité 0 : patrimoine ; 1 : grands lieux publics. Le reste (salles de sport, écoles, agences, résidences…) est ignoré.
PATRIMOINE = re.compile(r"mosqu|جامع|مسجد|زاوية|zaouia|marabout|monument|musée|متحف|histor|archéo|archeo|ruine|médina|medina|souk|"
                        r"\bfort\b|kasbah|église|synagogue|fontaine|\bla jarre\b|الجرة|arc de|قوس", re.I)
PUBLIC = re.compile(r"\bplace\b|parc|jardin|stade|mairie|municipalit|gare\b|port\b|marina|marché|phare|théâtre|plage", re.I)
EXCLU = re.compile(r"gym|fitness|academ|école|ecole|institut|formation|auto|tour op|tourism|voyage|agence|résidence|residence|"
                   r"quad|bowling|bar\b|café|cafe|restaurant|hôtel|hotel|location|club|night|shop|store|training|pharma|para\b|orthop|"
                   r"immobil|exchange|change|ceram|céram|confort|montessori|festival|magique|villa\b|diyar|معهد|مدرسة", re.I)
GENERIQUES = {"plage", "beach", "hammamet", "nabeul", "yasmine", "tunisie", "tunisia", "medina", "park", "parc", "place", "grand"}


def get(url, binary=False):
    """requête polie : pause entre deux appels, et attente quand le serveur dit « trop de requêtes » (429)"""
    for essai in range(6):
        time.sleep(1.2)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                data = r.read()
            return data if binary else json.loads(data)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and essai < 5:
                wait = int(e.headers.get("Retry-After") or 0) or 15 * (essai + 1)
                print(f"    serveur saturé, pause {wait} s…"); time.sleep(wait); continue
            raise


def plain(s):
    s = html.unescape(re.sub(r"<[^>]+>", "", s or ""))
    s = re.sub(r"\((talk|discussion)[^)]*\)|\([^)]*wikipedia[^)]*\)", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()[:80]


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"[^a-z0-9؀-ۿ ]", " ", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def slug(s, i):
    return f"{i:04d}_" + (re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")[:40] or "lieu") + ".jpg"


def commons(lat, lon, nom):
    """photo libre la plus pertinente à moins de 120 m : d'abord celles dont le titre reprend le nom du lieu"""
    q = get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "list": "geosearch", "gscoord": f"{lat}|{lon}", "gsradius": 120, "gsnamespace": 6,
        "gslimit": 20, "format": "json"}))
    hits = q.get("query", {}).get("geosearch", [])
    if not hits:
        return None
    words = [w for w in norm(nom).split() if len(w) > 3 and w not in GENERIQUES]
    # une photo n'est retenue que si son titre reprend le nom du lieu, ou si elle a été prise à moins de 30 m
    good = [h for h in hits if sum(w in norm(h["title"]) for w in words) > 0 or h["dist"] < 30]
    good.sort(key=lambda h: (-sum(w in norm(h["title"]) for w in words), h["dist"]))
    for h in good[:3]:
        info = get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "titles": h["title"], "prop": "imageinfo", "iiprop": "url|extmetadata|mime",
            "iiurlwidth": 640, "format": "json"}))
        page = next(iter(info["query"]["pages"].values()))
        ii = (page.get("imageinfo") or [{}])[0]
        if not ii.get("mime", "").startswith("image/jpeg") and not ii.get("mime", "").startswith("image/png"):
            continue
        md = ii.get("extmetadata", {})
        lic = plain(md.get("LicenseShortName", {}).get("value"))
        if not lic or not re.search(r"CC|public domain|domaine public|PD", lic, re.I):
            continue
        return {"url": ii.get("thumburl") or ii["url"], "auteur": plain(md.get("Artist", {}).get("value")) or "Wikimedia Commons",
                "licence": lic, "source": ii.get("descriptionurl", "https://commons.wikimedia.org")}
    return None


def mapillary(lat, lon, token):
    d = 0.0006
    js = get("https://graph.mapillary.com/images?" + urllib.parse.urlencode({
        "access_token": token, "bbox": f"{lon - d},{lat - d},{lon + d},{lat + d}", "limit": 5,
        "fields": "id,thumb_1024_url,creator,computed_geometry"}))
    best = None
    for im in js.get("data", []):
        c = (im.get("computed_geometry") or {}).get("coordinates")
        dist = math.hypot((c[0] - lon) * 89000, (c[1] - lat) * 111000) if c else 99
        if im.get("thumb_1024_url") and (best is None or dist < best[0]):
            best = (dist, im)
    if not best:
        return None
    im = best[1]
    return {"url": im["thumb_1024_url"], "auteur": (im.get("creator") or {}).get("username", "Mapillary"),
            "licence": "CC BY-SA 4.0", "source": f"https://www.mapillary.com/app/?pKey={im['id']}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zone", default="nabeul_city")
    ap.add_argument("--max", type=int, default=300)
    ap.add_argument("--refaire", action="store_true", help="efface les photos déjà trouvées et recommence")
    a = ap.parse_args()
    world = json.load(open(os.path.join(ROOT, "web", "world", a.zone, "world.json"), encoding="utf-8"))
    lon0, lat0 = world["origine_lon_lat"]; K = math.cos(math.radians(lat0))
    sec_f = os.path.join(ROOT, "config", "secrets.json")
    token = (json.load(open(sec_f, encoding="utf-8")) if os.path.exists(sec_f) else {}).get("mapillary_token")
    def prio(p):
        t = p.get("type_fr", "") + " " + p["nom"]
        if EXCLU.search(t) and not PATRIMOINE.search(t):
            return None
        return 0 if PATRIMOINE.search(t) else 1 if PUBLIC.search(t) else None
    lieux = sorted([p for p in world.get("lieux", []) if prio(p) is not None], key=prio)
    seen, uniq = set(), []
    for p in lieux:
        k = (p["nom"], round(p["x"] / 40), round(p["y"] / 40))
        if k not in seen:
            seen.add(k); uniq.append(p)
    uniq = uniq[:a.max]
    os.makedirs(OUT, exist_ok=True)
    idx_f = os.path.join(OUT, "index.json")
    if a.refaire and os.path.isdir(OUT):
        for f in os.listdir(OUT):
            os.remove(os.path.join(OUT, f))
    index = json.load(open(idx_f, encoding="utf-8")) if os.path.exists(idx_f) else []
    done = {(e["nom"], round(e["x"]), round(e["y"])) for e in index}
    print(f"{len(uniq)} lieux importants à illustrer ({len(done)} déjà faits)")
    for i, p in enumerate(uniq):
        if (p["nom"], round(p["x"]), round(p["y"])) in done:
            continue
        lon, lat = lon0 + p["x"] / (111320 * K), lat0 + p["y"] / 110574
        ph = None
        try:
            ph = commons(lat, lon, p["nom"])
        except Exception as e:
            print(f"  Commons : {e}")
        if not ph and token:
            try:
                ph = mapillary(lat, lon, token)
            except Exception as e:
                print(f"  Mapillary : {e}")
        if not ph:
            print(f"  [{i + 1}/{len(uniq)}] {p['nom']} : aucune photo libre trouvée"); continue
        f = slug(p["nom"], i)
        try:
            open(os.path.join(OUT, f), "wb").write(get(ph["url"], binary=True))
        except Exception as e:
            print(f"  téléchargement raté : {e}"); continue
        index.append({"nom": p["nom"], "type": p.get("type_fr", ""), "x": p["x"], "y": p["y"], "fichier": f,
                      "auteur": ph["auteur"], "licence": ph["licence"], "source": ph["source"]})
        json.dump(index, open(idx_f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"  [{i + 1}/{len(uniq)}] {p['nom']} : photo de {ph['auteur']} ({ph['licence']})")

    print(f"Terminé : {len(index)} lieux avec photo. Recharge le jeu (Ctrl+F5).")


if __name__ == "__main__":
    main()
