# Nabeul City — état du projet (7 décembre 2026)

## Décisions
- Nom : **Nabeul City**. Jeu 3D en monde ouvert (RPG, quêtes, infiltration, combat) sur la vraie carte de Nabeul + Hammamet. Usage personnel, non commercial.
- Départ du héros : **oued Souhil, croisement avec l'avenue Habib Thameur** (x ≈ -812, y ≈ 583 m depuis la mairie). L'oued est un **lit de sable sec** (cours d'eau intermittent), pas une rivière.
- Données : **Overture Maps** (bâtiments Microsoft/Google/OSM, rues, lieux, mer, sols, murs) + **Copernicus DEM 30 m**. Plus besoin d'OSM/Overpass (serveurs instables).
- **Google** : interdiction de copier modèles/images, même en perso. Seul l'affichage **en direct** via Cesium for Unreal est autorisé (clé API, internet, crédits affichés). Couverture 3D de Nabeul à vérifier dans Google Earth.
- Moteur cible pour le réalisme : **Unreal Engine 5** (Lumen, Megascans). Le navigateur (three.js) sert d'explorateur/vérification.

## Dépôt (à pousser sur GitHub)
- `pipeline/collect.py` : collecte (zones nabeul, hammamet, nabeul_city)
- `pipeline/build.py` : monde en tuiles de 500 m (glb + collisions + relief), world.json, minimap
- `web/` : explorateur avec chargement des tuiles, téléportation, mode exploration
- `unreal/import_tiles.py` + `docs/UNREAL.md` : import UE5 (v0, non testé)

## Testé
- Zone nabeul, 25 tuiles autour du départ : 47–64 s sur 2 cœurs, ~1,3 Mo par tuile urbaine. Page « Nabeul City » publiée avec ces 25 tuiles.

## Prochaines étapes
1. L'utilisateur crée le dépôt GitHub et pousse le zip ; lance `collect.py --zone nabeul_city` puis `build.py`.
2. Vérifier la couverture Google 3D de Nabeul + carte graphique du PC (pour Unreal).
3. Unreal : tester l'import, matériaux Megascans par couche, personnage Third Person.
4. Réalisme : façades modulaires, oued plus contrasté, mobilier urbain, PNJ/voitures, jour/nuit.
5. Gameplay : quêtes, dialogues, inventaire, combat, infiltration.
