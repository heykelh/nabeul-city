"""
Met Nabeul City en ligne, exactement comme sur http://localhost:8000.

Méthode par défaut, SANS carte bancaire : la carte va sur Cloudflare Pages (gratuit, 20 000 fichiers et 25 Mo par fichier max).
    python tools/deploy.py --zone nabeul_city              # prépare dist_carte/ puis lance wrangler (envoie seulement ce qui a changé)
    -> réglage : "pages_projet" dans config/secrets.json (par défaut nabeul-city-carte)

Ancienne méthode (Cloudflare R2, peut demander une carte bancaire) : --hebergeur r2
  - la carte (web/world/<zone>, ~1,5 Go, des milliers de fichiers) va sur Cloudflare R2 (10 Go gratuits, sortie gratuite) ;
  - le jeu (pages, scripts, modèles, textures : quelques dizaines de Mo) va sur Vercel.

    pip install boto3
    python tools/deploy.py --zone nabeul_city        # envoie la carte (seulement ce qui a changé) et prépare dist/
    npx vercel deploy dist --prod                     # publie le jeu (la première fois : connexion à ton compte)

Réglages dans config/secrets.json (voir docs/DEPLOIEMENT.md) : r2_account_id, r2_access_key_id, r2_secret_access_key,
r2_bucket, r2_public_url. Ces clés R2 restent sur ton PC : elles ne sont jamais copiées dans le site.
"""
import argparse
import gzip
import hashlib
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
DIST = os.path.join(ROOT, "dist")
PUBLIQUES = ("esri_api_key", "maptiler_key", "satellite_url", "mapillary_token")
TYPES = {".glb": "model/gltf-binary", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".txt": "text/plain; charset=utf-8"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zone", default="nabeul_city")
    ap.add_argument("--sans-carte", action="store_true", help="ne prépare que dist/ (la carte est déjà en ligne)")
    ap.add_argument("--hebergeur", choices=("pages", "r2"), default="pages")
    a = ap.parse_args()
    sec = json.load(open(os.path.join(ROOT, "config", "secrets.json"), encoding="utf-8"))
    if a.hebergeur == "pages":
        return pages(a, sec)
    need = ("r2_account_id", "r2_access_key_id", "r2_secret_access_key", "r2_bucket", "r2_public_url")
    miss = [k for k in need if not sec.get(k)]
    if miss:
        sys.exit(f"Il manque dans config/secrets.json : {', '.join(miss)} (voir docs/DEPLOIEMENT.md)")
    pub = sec["r2_public_url"].rstrip("/") + "/"

    if not a.sans_carte:
        import boto3
        from botocore.config import Config
        s3 = boto3.client("s3", endpoint_url=f"https://{sec['r2_account_id']}.r2.cloudflarestorage.com",
                          aws_access_key_id=sec["r2_access_key_id"], aws_secret_access_key=sec["r2_secret_access_key"],
                          region_name="auto", config=Config(retries={"max_attempts": 5}))
        bucket = sec["r2_bucket"]
        try:   # le navigateur doit pouvoir lire la carte depuis le site Vercel (et depuis localhost)
            s3.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": [
                {"AllowedOrigins": ["*"], "AllowedMethods": ["GET", "HEAD"], "AllowedHeaders": ["*"], "MaxAgeSeconds": 86400}]})
        except Exception as e:
            print("  CORS non réglé automatiquement (règle-le dans le tableau de bord R2, voir docs/DEPLOIEMENT.md) :", e)
        src = os.path.join(WEB, "world", a.zone)
        if not os.path.isdir(src):
            sys.exit(f"Carte introuvable : {src} (lance d'abord la construction)")
        cache_f = os.path.join(ROOT, "data", f".deploy_{a.zone}.json")
        cache = json.load(open(cache_f)) if os.path.exists(cache_f) else {}
        files = [os.path.join(d, f) for d, _, fs in os.walk(src) for f in fs if not f.endswith(".meta.json")]
        sent = 0
        for n, f in enumerate(sorted(files), 1):
            rel = os.path.relpath(f, os.path.join(WEB, "world")).replace(os.sep, "/")
            raw = open(f, "rb").read()
            h = hashlib.sha1(raw).hexdigest()
            if cache.get(rel) == h:
                continue
            ext = os.path.splitext(f)[1].lower()
            body, extra = raw, {}
            if ext in (".glb", ".json", ".txt"):           # compressé : 2 à 3 fois moins à télécharger
                body, extra = gzip.compress(raw, 6), {"ContentEncoding": "gzip"}
            s3.put_object(Bucket=bucket, Key=rel, Body=body, ContentType=TYPES.get(ext, "application/octet-stream"),
                          CacheControl="public, max-age=86400", **extra)
            cache[rel] = h; sent += 1
            if sent % 50 == 0:
                json.dump(cache, open(cache_f, "w"))
            print(f"  carte : {n}/{len(files)} fichiers ({sent} envoyés)", end="\r")
        json.dump(cache, open(cache_f, "w"))
        print(f"\n  carte en ligne : {pub}{a.zone}/world.json ({sent} fichiers envoyés, le reste était déjà à jour)")

    # site pour Vercel : tout web/ sauf la carte, avec les clés publiques et l'adresse de la carte
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    shutil.copytree(WEB, DIST, ignore=shutil.ignore_patterns("world", "config.local.js", "sources"))
    cfg = {k: v for k, v in sec.items() if k in PUBLIQUES and v and "..." not in str(v)}
    cfg["monde_url"] = pub
    open(os.path.join(DIST, "config.local.js"), "w", encoding="utf-8").write("window.NC_CONFIG = " + json.dumps(cfg) + ";\n")
    json.dump({"cleanUrls": True, "headers": [{"source": "/assets/(.*)", "headers": [{"key": "Cache-Control", "value": "public, max-age=604800"}]}]},
              open(os.path.join(DIST, "vercel.json"), "w"), indent=2)
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(DIST) for f in fs) / 1e6
    count = sum(len(fs) for _, _, fs in os.walk(DIST))
    print(f"  site prêt dans dist/ : {count} fichiers, {size:.1f} Mo (limite Vercel gratuit : 100 Mo)")
    print("Étape suivante : npx vercel deploy dist --prod")
    print("Pense à autoriser l'adresse de ton site (https://….vercel.app/*) dans les référents de ta clé Esri.")


def pages(a, sec):
    """carte sur Cloudflare Pages : dossier dist_carte/<zone> (liens physiques, aucune copie) + règle CORS, puis wrangler"""
    import subprocess
    projet = sec.get("pages_projet") or "nabeul-city-carte"
    src = os.path.join(WEB, "world", a.zone)
    if not os.path.isdir(src):
        sys.exit(f"Carte introuvable : {src} (lance d'abord la construction)")
    out = os.path.join(ROOT, "dist_carte")
    if os.path.exists(out):
        shutil.rmtree(out)
    big, n = [], 0
    for d, _, fs in os.walk(src):
        for f in fs:
            if f.endswith(".meta.json"):
                continue
            s_ = os.path.join(d, f)
            t_ = os.path.join(out, a.zone, os.path.relpath(s_, src))
            os.makedirs(os.path.dirname(t_), exist_ok=True)
            try:
                os.link(s_, t_)
            except OSError:
                shutil.copy2(s_, t_)
            n += 1
            if os.path.getsize(s_) > 25 * 1024 * 1024:
                big.append(os.path.relpath(s_, src))
    with open(os.path.join(out, "_headers"), "w") as f:    # le jeu (sur Vercel ou localhost) a le droit de lire la carte
        f.write("/*\n  Access-Control-Allow-Origin: *\n  Cache-Control: public, max-age=86400\n")
    print(f"  carte prête dans dist_carte/ : {n} fichiers (limite gratuite : 20 000)")
    if n > 19900:
        sys.exit("  trop de fichiers pour Cloudflare Pages gratuit : déploie une zone plus petite (--zone nabeul)")
    if big:
        sys.exit("  fichiers de plus de 25 Mo (refusés par Cloudflare Pages) : " + ", ".join(big[:5]) + " — dis-le à Claude")
    url = f"https://{projet}.pages.dev/"
    cmd = f"npx wrangler pages deploy dist_carte --project-name {projet} --branch main --commit-dirty=true"
    print(f"  envoi : {cmd}  (la première fois, connexion à ton compte Cloudflare dans le navigateur)")
    r = subprocess.run(cmd, shell=True, cwd=ROOT)
    if r.returncode != 0:
        print("  wrangler a échoué : vérifie que Node.js est installé, puis relance la commande ci-dessus.")
        return
    print(f"\n  carte en ligne : {url}{a.zone}/world.json")
    print(f"  Dans Vercel, variable NC_MONDE_URL = {url}")
    if sec.get("pages_projet") is None:
        print('  (astuce : ajoute "pages_projet": "' + projet + '" à config/secrets.json si tu changes de nom de projet)')


if __name__ == "__main__":
    main()
