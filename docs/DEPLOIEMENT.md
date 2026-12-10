# Mettre Nabeul City en ligne (Vercel + Cloudflare R2)

La carte complète pèse environ 1,5 Go et compte des milliers de fichiers : c'est trop pour Vercel en gratuit
(100 Mo de fichiers par déploiement). On sépare donc :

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

## 3. Vercel (une seule fois)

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
