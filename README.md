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
| Espace | sauter |
| F / X | coup de poing / coup de pied |
| E | interagir |
| C | s'asseoir / se relever |
| V | mode exploration (28 m/s, pour traverser la ville) |
| Souris (glisser) / molette | tourner la caméra / zoom |
| R | revenir au point de départ choisi |
| M | zoom de la mini-carte |
| G | qualité graphique : rapide / normale / belle (mémorisée) — « rapide » pour les petits PC |
| P / N | vraie photo de rue Mapillary la plus proche / photo suivante |
| Menu en haut à gauche | se téléporter : Oued Souhil, mairie, médina de Nabeul, médina d'Hammamet, Yasmine |

---

## Satellite, photos de rue et mobilier urbain réels

Avec deux clés gratuites (Esri + Mapillary), le jeu plaque la **vraie photo satellite** sur le sol et les toits,
place le **mobilier urbain réel** détecté sur les photos de rue (lampadaires, panneaux, feux, bancs, enseignes,
passages piétons) et affiche la **vraie photo de la rue** (touche P). Guide pas à pas : [`docs/CLES_API.md`](docs/CLES_API.md).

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
web/                  le jeu (three.js) : tuiles chargées autour du joueur, collisions, relief, ciel physique,
                      personnage animé, matériaux (web/js/materials.js : textures + fenêtres et volets dessinés
                      par la carte graphique, étage par étage)
tools/make_textures.py  textures procédurales (libres de droits) -> web/assets/textures/
tools/make_monuments.py textures des monuments faits sur mesure (mosquée Sidi Achour) -> web/assets/monuments/
tools/make_facades.py   bibliothèque de façades "Nabeul" -> web/assets/facades/atlas.jpg (voir docs/FACADES_IA.md)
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
- [x] Réalisme v1 : textures, façades à fenêtres et volets bleus, ciel physique, ombres, personnage animé (76 animations)
- [x] Mosquées réelles (repérées par leur nom) avec coupole et minaret carré tunisien
- [x] Satellite en direct (Esri) sur sols et toits, mobilier urbain réel et photos de rue (Mapillary)
- [ ] Unreal Engine 5 (plus tard, avec une carte graphique dédiée) → [`docs/UNREAL.md`](docs/UNREAL.md)
- [ ] Option décor Google 3D en direct (Cesium for Unreal, conforme aux conditions Google)
- [ ] Façades v2 : balcons, auvents, réservoirs d'eau et paraboles sur les toits, enseignes des commerces réels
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

## Relief terrain nu (FABDEM)

`collect.py` télécharge aussi FABDEM, le relief Copernicus débarrassé des toits et des arbres (licence CC BY-NC-SA 4.0, usage non commercial). Il lit seulement la tuile utile dans l'archive de l'université de Bristol. Si ça échoue (réseau, archive trop lente), télécharge à la main `N30E010-N40E020_FABDEM_V1-0.zip` sur data.bris.ac.uk (jeu de données FABDEM), extrais `N36E010_FABDEM_V1-0.tif` dans `data/fabdem/`, puis relance `python pipeline/collect.py --zone nabeul_city`. Sans FABDEM, le jeu garde Copernicus lissé.

## Hauteurs par quartier

`config/hauteurs.json` règle le nombre d'étages des bâtiments dont la hauteur est inconnue (presque tous), quartier par quartier. Les valeurs de départ sont des estimations à caler sur des vues aériennes.

## Hauteurs réelles (Open Buildings 2.5D)

`collect.py` lit aussi les hauteurs de bâtiments d'Open Buildings 2.5D Temporal (Google Research, 2023, CC BY 4.0 / ODbL), estimées par IA depuis les images Sentinel-2 à environ 4 m de résolution. Seules les tuiles de Nabeul et Hammamet sont lues (`config/openbuildings_2023.txt`). `build.py` les applique aux bâtiments sans hauteur Overture ; ceux que le modèle ne voit pas gardent les hauteurs par quartier. Lancer seul : `python pipeline/heights.py --zone nabeul_city`.

## Mettre à jour sans tout relancer

| Ce qui a changé | Quoi lancer | Durée |
|---|---|---|
| Rien, je veux juste jouer | `tools\jouer.bat` | immédiat |
| Fichiers du jeu (`web/js/…`), façades, textures | `tools\jouer.bat` puis Ctrl+F5 dans le navigateur | immédiat |
| `pipeline/build.py` ou `config/*.json` | `tools\maj.bat` | load ~30 s + tuiles à refaire |
| Nouvelles données, première installation | `tools\run_all.bat` | long |

`build.py` est incrémental : chaque tuile garde une signature (code, réglages, données). Si rien n'a changé, elle n'est pas refaite ; une construction interrompue reprend où elle s'était arrêtée. `--tout` force la reconstruction complète. Pour tester vite autour du départ : `python pipeline/build.py --zone nabeul_city --only 2`.

## Lieux faits d'après les vidéos de Nabeul

- **Corniche** : promenade dallée rose côté mer, muret blanc coiffé de carreaux verts, plots rouges et blancs, grands lampadaires à deux bras (rues du front de mer sans bâtiment entre la rue et la plage).
- **Médina** : rues pavées, étals du souk avec bâches colorées et vêtements suspendus ; **Grande Mosquée** à coupole verte et minaret en brique.
- **Néapolis** : murets romains arasés, sols de mosaïque, pavillon d'entrée.
- **Avenues** : ficus taillés en voûte à troncs chaulés, bordures rouge et blanc, araucarias, voitures garées dont beaucoup de taxis jaunes ; immeubles de bureaux vitrés au centre moderne.

## Graphismes

- **Heure du jour** (touche H) : matin, midi, après-midi, coucher de soleil, nuit ; Maj+H fait passer le temps (1 h de jeu = 2 min).
  La nuit, des fenêtres et les vitrines s'allument, les lampadaires éclairent la rue.
- **Post-traitement** (qualités normale et belle, touche G) : occlusion ambiante (GTAO), halo des lumières, étalonnage méditerranéen.
- **Mer animée** avec reflets du ciel, eau turquoise et écume au bord des plages.
- **Relief** des façades (fenêtres en creux, volets en saillie) et des sols, calculé par `tools/relief.py`.
- **Modèles détaillés** (`tools/make_props.py`) : palmiers, ficus, araucarias, arbres, buissons, voitures et taxis, lampadaires,
  affichés par instanciation avec deux niveaux de détail (près / loin).
- **Vie** : voitures qui roulent et passants sur les trottoirs autour du joueur (plus nombreux en qualité belle).
- **Textures photo** (optionnel, une fois, internet requis) : `python tools/get_textures.py` (Poly Haven, CC0).

## Mosquées, minarets et monuments exacts (OpenStreetMap)

`collect.py` (étape 4) récupère dans OpenStreetMap toutes les mosquées cartographiées (forme exacte), les minarets
(position et hauteur quand elles sont renseignées), les monuments, fontaines, tours, l'Arc de Nabeul, la Jarre et les sites
archéologiques (forme exacte de Néapolis). La construction écrit la liste des mosquées dans `web/world/<zone>/mosquees.txt` :
envoie une photo de celles que tu veux voir modélisées exactement comme en vrai.

Caméra : souris vers le bas pour lever les yeux (jusqu'au sommet d'un minaret), molette pour s'approcher.

## Mettre en ligne

Voir `docs/DEPLOIEMENT.md` : le jeu sur Vercel, la carte sur Cloudflare R2, avec `tools/deploy.py`.

## Se repérer et se déplacer

- **Nom du quartier** en grand quand on y entre, **nom de la rue** en bas à gauche. Les quartiers viennent d'Overture
  (`division_area`) et d'OpenStreetMap (lieux-dits, limites administratives), sinon de `config/hauteurs.json`.
- **Touche T : aller à…** une adresse, une rue, un lieu, un quartier, des coordonnées GPS (`36.4513, 10.7356`) ou un lien
  Google Maps (`…@36.45,10.73…`). Si la carte ne connaît pas l'adresse, le jeu demande à OpenStreetMap (Nominatim).
- **Photos réelles des lieux importants** (une fois, internet requis) : `python tools/photos_lieux.py --zone nabeul_city`.
  Photos libres seulement (Wikimedia Commons, sinon Mapillary), avec auteur et licence affichés dans le jeu.
- Construire un petit coin pour tester : `python pipeline/build.py --zone nabeul_city --only 2 --centre=-812,583`
  (le signe `=` est nécessaire quand le premier nombre est négatif).

## Chargement plus rapide

Si Node.js est installé, `maj.bat` installe une fois `gltfpack` (`npm install`) et chaque tuile est compressée (meshopt) :
4 à 6 fois plus légère, chargement beaucoup plus rapide, et carte en ligne 5 fois plus petite. Sans Node.js, tout marche
quand même, juste plus lentement. Les shaders sont compilés pendant l'écran de chargement.


### Planches de photos Mapillary par quartier

    python tools/planches_mapillary.py --zone nabeul_city        (après une construction ; jeton Mapillary requis)

Le script crée une planche JPG par quartier, avec des photos de rue Mapillary géolocalisées, plus un fichier index.csv (position, date, cap, auteur et lien de chaque photo). Le tout est rassemblé dans planches_mapillary.zip, à envoyer à Claude pour caler hauteurs, couleurs et commerces quartier par quartier. Licence des photos : CC BY-SA 4.0.


### Passants, voitures et palmiers réalistes (décembre 2026)

Les modèles sont déjà dans `web/assets/` ; les scripts servent seulement à les refaire ou les modifier.

    python tools/make_people.py     # 9 corps MakeHuman (CC0) : hommes, femmes, jeunes, anciens ; tenues de Nabeul
    python tools/make_cars.py       # citadine, berline, SUV, pick-up, utilitaire, louage blanc à bande rouge
    python tools/make_props.py      # palmiers dattiers, Washingtonia, Phoenix (ronds-points), ficus, oliviers…

Tenues tirées au sort par passant : jean et t-shirt, chemise, blouson, survêtement, hijab avec tunique et jupe
longue ou jean, jebba et chéchia rouge, kachabia de laine, sefsari crème des femmes âgées. Le héros est un jeune
homme en jean et blouson ; ajouter `?kaykit` à l'adresse pour revenir à l'ancien personnage.

### Rues absentes des cartes

`collect.py` (étape 5) récupère les routes repérées par l'IA de Microsoft sur les images aériennes (ODbL) et les
traces des séquences de photos Mapillary (rues et ruelles réellement parcourues). `build.py` ne garde que ce qui est
à plus de 9 m d'une rue connue et ne traverse pas de maisons ; le nombre ajouté s'affiche pendant la construction.

### Bâtiments refaits d'après tes photos (config/batiments_reels.json)

Chaque entrée remplace le bâtiment qui se trouve au point GPS indiqué (touche L dans le jeu pour copier la position).
Champs possibles : etages, murs (une couleur par étage), style_fenetres, fer (noir, vert, blanc, bleu, brun, gris),
balcon_angle (balcon filant sur les murs côté rue, garde-corps, colonnes), auvent_etage, faience_rdc, grilles_rdc,
cage_escalier_brique ; "type": "mosquee" avec un minaret « faience » ; "annuler_mosquees" pour retirer une mosquée
mal placée dans les données. Après une modification : tools\maj.bat.

### Base « à la GTA » (décembre 2026)

- **Voitures** : F près d'une voiture (garée ou qui roule) pour la prendre, F pour descendre. Z/S accélérer, freiner,
  marche arrière ; Q/D tourner ; Espace frein à main (dérapage) ; Maj turbo ; K klaxon. Compteur en km/h et modèle.
  Chocs contre les murs et les voitures, passants renversés qui se relèvent en râlant, passants qui s'écartent.
- **Circulation** : citadines, berlines, SUV, pick-up Isuzu, utilitaires, louages, Renault 4L, camions Isuzu NPR,
  bus SRTG sur les grands axes. Les voitures freinent et klaxonnent si on leur barre la route.
- **Grands axes élargis** et moins de voitures garées pour pouvoir rouler.
- **Trains SNCFT** sur les vraies voies, **passages à niveau** (barrières, feux, sonnerie) ; `?train` dans l'adresse
  pour en faire passer un tout de suite.
- **Chats errants** de toutes les robes, qui se battent parfois (nuage de poussière, miaulements).
- **Marchands ambulants** avec charrette (figues de Barbarie, pastèques, ferraille, graines, beignets, jasmin) qui
  crient en arabe tunisien ; passants qui papotent et râlent (web/js/repliques.js), sous-titres arabe + français.
- **Sons** fabriqués par le navigateur ; de vrais enregistrements peuvent les remplacer (web/assets/sons/LISEZMOI.txt).
- **Maison n° 55-57** refaite élément par élément ("modele": "detaillee" dans config/batiments_reels.json).
