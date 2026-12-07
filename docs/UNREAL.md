# Nabeul City dans Unreal Engine 5

Le navigateur sert à vérifier la carte. Le **réalisme** (lumière Lumen, matériaux photo, végétation dense,
personnage animé) vient d'Unreal Engine 5. Ce guide part des tuiles produites par `pipeline/build.py`.

> **Statut** : le script `unreal/import_tiles.py` n'a pas encore été testé dans Unreal. Signale-moi le moindre
> message d'erreur, je corrige.

## 1. Installer

1. **Epic Games Launcher** → onglet Unreal Engine → installer **Unreal Engine 5.4 ou plus récent**.
2. Configuration conseillée : carte graphique avec 8 Go de mémoire vidéo (RTX 3060 / RX 6700 ou mieux), 32 Go de RAM.
3. Nouveau projet → **Jeux → Third Person** (Blueprint), nom : `NabeulCity`.
4. Menu **Edit → Plugins** : vérifier que **Python Editor Script Plugin** et **Interchange glTF** sont activés, puis redémarrer.

## 2. Importer le monde

1. Construis le monde : `python pipeline/build.py --zone nabeul_city` (ou `--zone nabeul --only 2` pour essayer).
2. Dans Unreal : **Tools → Execute Python Script…** → choisis `unreal/import_tiles.py`.
   La première fois, ouvre le script dans un éditeur de texte et remplace `TILES_DIR` par le chemin de
   `web/world/<zone>/tiles` sur ton PC.
3. Le script :
   - importe chaque tuile `.glb` dans `/Game/NabeulCity/Tiles` (Unreal convertit tout seul les mètres en centimètres et l'axe vertical) ;
   - crée un matériau `M_NabeulVertexColor` qui reprend les couleurs du pipeline ;
   - active des collisions précises sur les bâtiments, les murs et le sol, pour que le personnage marche dans la ville ;
   - place toutes les tuiles dans le niveau ouvert, à leur position réelle (tout est calé sur l'origine 0, 0, 0).
4. Place le **Player Start** au départ du héros : x = valeur `points_de_depart.heros.x` de `world.json` × 100,
   y = − `points_de_depart.heros.y` × 100 (Unreal compte en centimètres, axe Y inversé), z = altitude + 200.
5. Appuie sur **Play** : tu marches dans l'oued Souhil.

Pour la carte complète (plusieurs centaines de tuiles), crée le niveau avec **File → New Level → Open World** :
le *World Partition* d'Unreal ne charge que les tuiles proches du joueur.

## 3. Le rendre réaliste

| Couche (nom du maillage) | Matériau Megascans conseillé (gratuit via Fab) |
|---|---|
| `Routes` | asphalte usé |
| `Trottoirs` | dalles béton / pavés |
| `Sol`, `Sol_nu` | terre sableuse sèche |
| `Lit_oued_sec` | gravier de rivière, galets |
| `Plage` | sable de plage fin |
| `Batiments_*`, `Murs_*` | enduit blanc à la chaux (variation de teinte par instance) |
| `Portes_fenetres_bleues` | bois peint bleu |
| `Vegetation` | à remplacer par des palmiers, oliviers et lauriers-roses de Fab (Foliage) |

Ensuite : **Sky Atmosphere + Directional Light** (soleil méditerranéen, 20–30° de hauteur pour des ombres longues),
**Lumen** activé (par défaut en UE5), **Exponential Height Fog** léger et chaud.

## 4. Option : décor Google 3D en direct (légal)

Google interdit de copier ses modèles, mais autorise leur **affichage en direct** :

1. Installe **Cesium for Unreal** (gratuit, sur Fab) et crée un compte gratuit **Cesium ion**
   (gratuit tant que le jeu n'est pas vendu).
2. Panneau Cesium → **Quick Add → Google Photorealistic 3D Tiles** (ou *Cesium World Terrain + Bing Maps Aerial*
   pour un sol photo réaliste partout).
3. Sur **CesiumGeoreference**, origine : latitude **36.44218**, longitude **10.72855** (mairie de Nabeul, notre point 0,0),
   hauteur : l'altitude du sol à cet endroit. Nos tuiles se superposent alors au décor Google.
4. Le jeu doit être **connecté à internet**, et la mention Google reste affichée (Cesium s'en charge).

Vérifie d'abord dans Google Earth si Nabeul est couverte en 3D (vue inclinée : les maisons ont du volume ?).
Sinon, Google n'apporte que la photo satellite posée sur le relief, ce qui reste un excellent sol.
