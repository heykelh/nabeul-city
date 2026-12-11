# Mettre Nabeul City en ligne

## Méthode recommandée, sans carte bancaire : jeu sur Vercel, carte sur Cloudflare Pages

La carte complète (~1,4 Go, quelques milliers de fichiers) est trop lourde pour Vercel en gratuit (100 Mo par déploiement)
et pour GitHub. Cloudflare Pages l'accepte gratuitement, sans carte bancaire : jusqu'à 20 000 fichiers et 25 Mo par fichier.

### A. Cloudflare Pages pour la carte (une fois)

1. Crée un compte gratuit sur **dash.cloudflare.com** (adresse e-mail seulement).
2. Installe **Node.js** (version LTS, nodejs.org) : il fournit `npx`.
3. Dans ton dossier, lance :
   ```
   python tools\deploy.py --zone nabeul_city
   ```
   La première fois, `wrangler` ouvre le navigateur pour te connecter à Cloudflare, puis demande de créer le projet
   `nabeul-city-carte` : accepte. L'envoi initial prend un moment ; les fois suivantes, seuls les fichiers modifiés partent.
4. À la fin, le script affiche l'adresse de la carte : `https://nabeul-city-carte.pages.dev/`.

### B. Vercel relié à GitHub pour le jeu

Voir la section 3 plus bas, avec `NC_MONDE_URL = https://nabeul-city-carte.pages.dev/`.

### Republier

- Le jeu : `git add . ; git commit -m "maj" ; git push` (Vercel republie tout seul).
- La carte (après `maj.bat`) : `python tools\deploy.py --zone nabeul_city`.

---

## Autre méthode : Cloudflare R2 (peut demander une carte bancaire)

Utilise `python tools\deploy.py --zone nabeul_city --hebergeur r2` et les étapes ci-dessous.

| Quoi | Où | Taille | Prix |
|---|---|---|---|
| Le jeu (pages, scripts, modèles, textures) | **Vercel** | ~10 Mo | gratuit |
| La carte (`web/world/…`) | **Cloudflare R2** | ~1,5 Go | gratuit jusqu'à 10 Go, téléchargements gratuits |

Le jeu en ligne est exactement celui de `localhost:8000` : il va simplement chercher la carte sur R2.

## 1. Cloudflare R2 (une seule fois, ~10 min)

1. Crée un compte sur **dash.cloudflare.com**, puis ouvre **R2 Object Storage** et active-le.
   Cloudflare peut demander un moyen de paiement même pour l'offre gratuite ; tant que tu restes sous 10 Go, rien n'est facturé.
2. **Create bucket** : nom `nabeul-city`, emplacement automatique.
3. Dans le bucket : **Settings → Public access → R2.dev subdomain → Allow**. Copie l'adresse publique (`https://pub-….r2.dev`).
4. Toujours dans Settings, **CORS policy** (si `deploy.py` n'a pas pu le faire lui-même) :
   ```json
   [{"AllowedOrigins": ["*"], "AllowedMethods": ["GET", "HEAD"], "AllowedHeaders": ["*"], "MaxAgeSeconds": 86400}]
   ```
5. Retour à R2 → **Manage API tokens → Create API token** : permission **Object Read & Write**, limité au bucket `nabeul-city`.
   Copie l'**Access Key ID**, le **Secret Access Key** et l'**Account ID** (affiché sur la page R2).

## 2. Ajouter ces réglages à `config/secrets.json`

Ouvre ton `config/secrets.json` (celui qui contient déjà tes clés Mapillary et Esri) et **ajoute** ces lignes,
sans rien effacer :

```json
  "r2_account_id": "ton_account_id",
  "r2_access_key_id": "ton_access_key_id",
  "r2_secret_access_key": "ton_secret",
  "r2_bucket": "nabeul-city",
  "r2_public_url": "https://pub-xxxxxxxx.r2.dev"
```

(Attention aux virgules : chaque ligne sauf la dernière du fichier se termine par une virgule.)
Ces clés R2 ne quittent jamais ton PC : ni le site, ni GitHub, ni le jeu local ne les reçoivent.

## 3. Vercel relié à GitHub (recommandé)

Le code est sur GitHub (sans la carte ni les clés, grâce au `.gitignore`), et Vercel republie le site tout seul à chaque `git push`.

1. Sur **vercel.com** : **Add New → Project → Import Git Repository**, choisis `heykelh/nabeul-city`.
2. Ne touche pas aux réglages de construction : `vercel.json` les fournit (aucun framework, dossier publié `web`).
3. **Environment Variables**, ajoute :
   - `NC_MONDE_URL` = l'adresse publique R2 (`https://pub-….r2.dev`)
   - `NC_ESRI_API_KEY` = ta clé Esri
   - `NC_MAPILLARY_TOKEN` = ton jeton Mapillary
4. **Deploy**. Ensuite, chaque `git push` republie le site.

La carte, elle, s'envoie toujours sur R2 avec `python tools\deploy.py --zone nabeul_city` (seulement ce qui a changé).
Tu peux ignorer l'étape `npx vercel deploy dist --prod` ci-dessous : c'est l'autre méthode, sans GitHub.

## 3 bis. Vercel sans GitHub (autre méthode)

1. Crée un compte sur **vercel.com** (gratuit, connexion possible avec GitHub).
2. Installe **Node.js** (version LTS) depuis nodejs.org : il fournit la commande `npx`.

## 4. Publier (et republier après chaque mise à jour)

```
pip install boto3
python tools\deploy.py --zone nabeul_city
npx vercel deploy dist --prod
```

- `deploy.py` envoie la carte sur R2 (la première fois ~1,5 Go, ensuite **seulement les fichiers qui ont changé**)
  et prépare le dossier `dist/` pour Vercel.
- `npx vercel deploy dist --prod` publie le site. La première fois, Vercel te connecte à ton compte et demande un nom de projet :
  tu obtiens une adresse du type `https://nabeul-city.vercel.app`.

## 5. Autoriser le site dans ta clé Esri

Sur location.arcgis.com, ouvre ta clé (Developer credentials) et ajoute aux référents : `https://nabeul-city.vercel.app/*`
(l'adresse exacte donnée par Vercel). Sans ça, le satellite ne s'affiche pas en ligne.

## À savoir

- Le site est public : toute personne qui a le lien peut jouer. Les clés Esri (limitée à ton adresse) et Mapillary (lecture seule)
  sont visibles dans le site, c'est prévu pour ce type de clé ; les clés R2, elles, ne le sont jamais.
- Pour juste republier le jeu sans renvoyer la carte : `python tools\deploy.py --sans-carte` puis `npx vercel deploy dist --prod`.
