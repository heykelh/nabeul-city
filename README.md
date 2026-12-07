# Nabeul City

Un jeu d'aventure en monde ouvert dans la **vraie** ville de Nabeul et Hammamet (Tunisie) :
RPG, quêtes, infiltration, combats, développement du personnage. Le héros commence dans le
quartier de l'**oued Souhil**, au croisement de l'oued et de l'avenue Habib Thameur.

Ce dépôt contient la **fabrique du monde** : un pipeline qui télécharge les données ouvertes
(bâtiments, rues, lieux, mer, végétation, relief) et construit une carte 3D réelle, découpée en
tuiles de 500 m, que l'on peut **explorer à pied dans le navigateur** et **importer dans Unreal Engine 5**.

> Projet personnel, non commercial. Aucune donnée Google n'est copiée dans ce dépôt (voir *Données et licences*).

---

## Démarrage rapide (Windows, Mac ou Linux)

Prérequis : **Python 3.12** recommandé (certaines bibliothèques 3D ne sont pas encore prêtes pour 3.13–3.14 ; sur Windows, cocher « Add python.exe to PATH » à l'installation) et **Git**.

```bash
git clone https://github.com/<ton-compte>/nabeul-city.git
cd nabeul-city
python -m pip install -r requirements.txt

# 1. Collecte des données ouvertes (10 à 20 min pour Nabeul + Hammamet)
python pipeline/collect.py --zone nabeul_city

# 2. Construction du monde 3D (20 à 60 min selon le PC, tous les cœurs sont utilisés)
python pipeline/build.py --zone nabeul_city

# 3. Jouer : ouvre http://localhost:8000 dans le navigateur
python tools/serve.py
```

Pour un premier essai en 2 minutes, construis seulement 5 × 5 tuiles autour du départ du héros :

```bash
python pipeline/collect.py --zone nabeul
python pipeline/build.py --zone nabeul --only 2
python tools/serve.py          # puis http://localhost:8000/?monde=nabeul
```

Ou tout d'un coup : `tools\run_all.bat` (Windows) ou `./tools/run_all.sh` (Mac/Linux).

### Commandes en jeu

| Touche | Action |
|---|---|
| Z Q S D, W A S D ou flèches | marcher |
| Maj | courir |
| V | mode exploration (28 m/s, pour traverser la ville) |
| Souris (glisser) / molette | tourner la caméra / zoom |
| R | revenir au point de départ choisi |
| M | zoom de la mini-carte |
| Menu en haut à gauche | se téléporter : Oued Souhil, mairie, médina de Nabeul, médina d'Hammamet, Yasmine |

---

## Zones

Définies dans [`config/world.json`](config/world.json) :

| Zone | Contenu | Taille |
|---|---|---|
| `nabeul` | Nabeul ville | 6 × 6 km |
| `hammamet` | Hammamet + Yasmine Hammamet | 10 × 8 km |
| `nabeul_city` | **tout** : Nabeul, Hammamet et la côte entre les deux | 21 × 14 km |

Le point (0, 0) du monde est la mairie de Nabeul ; x = est, y = nord, en mètres.

---

## Comment c'est fabriqué

```
pipeline/collect.py   Overture Maps (bâtiments, rues, lieux, eau, mer, sols, murs) + relief Copernicus 30 m
        │                -> data/raw/<zone>/
pipeline/build.py     relief lissé, rues, trottoirs, oueds secs, plages, parcs, forêts, vergers,
        │             bâtiments réels extrudés (portes et fenêtres bleues côté rue, murs de villa),
        │             palmiers, collisions, lieux réels
        │                -> web/world/<zone>/tiles/t_i_j.glb + .json, world.json, minimap.jpg
web/                  explorateur three.js : charge les tuiles autour du joueur, collisions, relief
tools/serve.py        petit serveur local
docs/UNREAL.md        importer le monde dans Unreal Engine 5 (+ option Google 3D en direct via Cesium)
```

**Ce qui est réel** : l'emprise et l'emplacement de chaque bâtiment (Microsoft, Google Open Buildings, OpenStreetMap
via Overture), toutes les rues avec leur type, la côte, l'oued Souhil (lit sec), les piscines, les parcs, les
cimetières, les vergers, la végétation, le relief et ~1 800 lieux nommés (cafés, commerces, mosquées…).

**Ce qui est estimé** : la hauteur de la plupart des bâtiments (déduite de leur surface quand elle est inconnue),
la couleur des façades (tirée au hasard dans la palette réelle de la ville), l'emplacement des portes.

---

## Feuille de route

- [x] Monde réel en tuiles, explorable à pied dans le navigateur
- [ ] Unreal Engine 5 : import des tuiles, personnage, matériaux réalistes, éclairage Lumen → [`docs/UNREAL.md`](docs/UNREAL.md)
- [ ] Option décor Google 3D en direct (Cesium for Unreal, conforme aux conditions Google)
- [ ] Façades détaillées : modules (portes, fenêtres, balcons, auvents) au lieu de simples volumes
- [ ] Lit de l'oued plus contrasté (galets, lauriers-roses), mobilier urbain (lampadaires, poubelles, enseignes)
- [ ] PNJ, voitures, cycle jour/nuit
- [ ] Systèmes de jeu : quêtes, dialogues, inventaire, combat, infiltration, progression du personnage

---

## Données et licences

Le **code** est sous licence MIT ([`LICENSE`](LICENSE)). Les **données** gardent leurs licences d'origine,
à créditer dans le jeu (voir [`ATTRIBUTIONS.md`](ATTRIBUTIONS.md)).

**Google Maps / Google Earth** : il est interdit d'en copier les modèles 3D ou les images, même pour un usage
personnel. La seule utilisation autorisée est l'affichage **en direct** (streaming) via l'API Map Tiles, par
exemple avec Cesium for Unreal — décrit dans `docs/UNREAL.md`. Rien de Google n'est stocké dans ce dépôt.

Les données téléchargées (`data/`) et le monde construit (`web/world/`) ne sont **pas** versionnés : chacun les
régénère avec les deux commandes du pipeline.

---

## En cas de problème

| Symptôme | Solution |
|---|---|
| `pip` échoue sur `rasterio` ou `mapbox_earcut` | installe Python **3.12** (python.org) et relance avec `py -3.12 -m pip install -r requirements.txt` |
| La collecte d'une couche échoue | relance `collect.py` : les couches déjà téléchargées sont gardées |
| `build.py` manque de mémoire | `--workers 2` (moins de cœurs = moins de mémoire) |
| Page blanche dans le navigateur | ouvre bien `http://localhost:8000` via `tools/serve.py`, pas le fichier `index.html` directement |
