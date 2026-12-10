# Clés gratuites pour le satellite et les photos de rue

Le jeu affiche la **vraie photo satellite** (sol, toits, cours, parkings) et la **vraie photo de la rue** (touche P),
et place le **mobilier urbain réel** (lampadaires, panneaux, feux, bancs, enseignes, passages piétons).
Ces images ne sont jamais copiées : elles sont demandées en direct pendant que tu joues. Il faut donc deux clés gratuites.

## 1. Clé Esri (photo satellite) — 5 minutes

1. Va sur **location.arcgis.com** → *Sign up* → crée un compte **ArcGIS Location Platform** (gratuit).
   Le niveau gratuit donne 2 000 000 tuiles de carte par mois : largement assez pour toi et tes proches.
2. Connecte-toi sur location.arcgis.com, clique **My portal**, puis **Content → New item → Developer credentials → API key credentials**
   (selon la version du site : *Developer credentials → New developer credential → API key credentials*).
3. Privilèges : coche **Location services → Basemaps → Static basemap tiles** (et *Basemap styles*).
4. Référents (sécurité) : ajoute `http://localhost:8000/*` (et plus tard l'adresse de ton site si tu le publies).
5. Choisis une date d'expiration (un an au maximum), puis **Generate** et copie la clé (elle commence par `AAPK…` ou `AAPT…`).
   Elle ne s'affiche qu'une fois : colle-la tout de suite dans `config/secrets.json` (étape 3). À l'expiration, regénère-la au même endroit.

Crédit affiché automatiquement dans le jeu : « Powered by Esri ».

## 2. Jeton Mapillary (photos de rue et mobilier urbain) — tu l'as déjà

C'est le *Client Token* créé pour la collecte (`MLY|…`). Sinon : mapillary.com → Dashboard → Developers →
Register application → coche *Read* → copie le **Client Token**.

## 3. Ranger les clés (une seule fois)

Copie `config/secrets.example.json` en **`config/secrets.json`** et remplis :

```json
{
  "mapillary_token": "MLY|ton_jeton",
  "esri_api_key": "AAPK_ta_cle"
}
```

`config/secrets.json` est dans `.gitignore` : il ne part **jamais** sur GitHub.

## 4. Relancer

```bash
python pipeline/collect.py --zone nabeul_city     # ajoute le mobilier urbain réel (Mapillary)
python pipeline/build.py --zone nabeul_city
python tools/serve.py                             # écrit web/config.local.js à partir de tes clés
```

Au démarrage, le serveur indique `Satellite : oui · Photos Mapillary : oui`.

## Ce que fait chaque touche

| Touche | Effet |
|---|---|
| G | qualité : rapide (satellite 1 m/pixel), normale (50 cm), belle (25 cm, plus lent) |
| P | ouvre la vraie photo de rue Mapillary la plus proche (N : photo suivante) |

## Limites honnêtes

- La photo satellite est vue **du ciel** : parfaite pour les toits, les rues, les cours ; les **façades** (murs)
  restent dessinées par le jeu, car aucun satellite ne voit les murs.
- Mapillary couvre surtout les grands axes, photographiés en 2017 et 2020 ; dans les petites ruelles, il y a peu ou pas d'objets.
- La page publiée sur claude.ai ne peut pas afficher le satellite ni les photos (elle bloque les sites extérieurs) :
  joue en local (`tools/serve.py`) ou sur ton propre site.
