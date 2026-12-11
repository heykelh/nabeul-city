# Données utilisées et crédits à afficher dans le jeu

| Donnée | Source | Licence | Mention à afficher |
|---|---|---|---|
| Rues, lieux, eau, occupation du sol, murs | Overture Maps Foundation, issu notamment d'OpenStreetMap | ODbL 1.0 / CDLA Permissive 2.0 selon la couche | « © contributeurs OpenStreetMap, Overture Maps Foundation » |
| Emprises de bâtiments | Overture Maps : Microsoft ML Buildings, Google Open Buildings, OpenStreetMap | ODbL 1.0 | « Bâtiments : Microsoft, Google Open Buildings, OpenStreetMap via Overture Maps » |
| Relief | Copernicus DEM GLO-30 | Licence Copernicus DEM (gratuite, attribution) | « Produit avec Copernicus WorldDEM-30 © DLR e.V. 2010-2014 et © Airbus Defence and Space GmbH 2014-2018 » |
| Héros et passants réalistes (corps, morphologies, squelette ; tenues et animations faites par tools/make_people.py) | MakeHuman (makehumancommunity.org), données publiées en CC0 en 2020 | CC0 (domaine public) | facultative : « Personnages : MakeHuman » |
| Rues absentes d'OpenStreetMap (collect.py, étape 5) | Microsoft ML Road Detections (Bing Maps / Maxar / Airbus), version GeoParquet de source.coop | ODbL | « Routes : © Microsoft, ODbL » |
| Traces de rues et ruelles parcourues (séquences de photos) | Mapillary | CC BY-SA 4.0 | « © Mapillary » |
| Personnage animé de secours (?kaykit dans l'adresse) (Rogue encapuchonné, 76 animations) | KayKit Adventurers Character Pack 1.0, Kay Lousberg (www.kaylousberg.com) | CC0 (domaine public) | facultative : « Personnage : KayKit by Kay Lousberg » |
| Textures (chaux, asphalte, pavés, galets, terre, sable, herbe, toit) | générées par `tools/make_textures.py` | MIT (ce dépôt) | — |
| Photo satellite (en direct, jamais stockée) | Esri World Imagery via ArcGIS Location Platform | conditions Esri | « Powered by Esri » + crédits de l'imagerie (affichés par le jeu) |
| Mobilier urbain (positions) et photos de rue | Mapillary | CC BY-SA 4.0 | « © Mapillary, CC BY-SA » (affiché par le jeu) |
| Décor Google 3D (option Unreal, en direct uniquement) | Google Maps Platform, Map Tiles API | Conditions Google Maps Platform | Logo et crédits Google affichés automatiquement par Cesium |

Règles importantes :
- Les données ODbL modifiées et redistribuées en tant que base de données doivent rester sous ODbL.
- **Aucune donnée Google ne doit être copiée** dans ce dépôt, ni dans le jeu (pas de capture, d'extraction ni de
  traçage à partir des images ou modèles Google). L'affichage en direct via l'API est la seule utilisation permise.

- **FABDEM** (relief terrain nu) : Hawker et al., université de Bristol / Fathom, CC BY-NC-SA 4.0, usage non commercial.

- **Google Open Buildings 2.5D Temporal** (hauteurs de bâtiments, 2023) : Google Research, CC BY 4.0 et ODbL v1.0, dérivé de Copernicus Sentinel-2. Liste des tuiles : saiga143/google-2.5d-bulk-download (MIT).

- **Textures photo** (si `tools/get_textures.py` est lancé) : Poly Haven, CC0 ; détail dans `web/assets/textures/SOURCES_PHOTO.md`.
