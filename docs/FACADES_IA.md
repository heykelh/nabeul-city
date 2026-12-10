# Façades « Nabeul » générées par IA

Le jeu habille chaque bâtiment avec des **tuiles de façade** : une image = **une travée (3,3 m de large) × un étage (3,2 m de haut)**.
Les tuiles sont posées côte à côte et empilées étage par étage, donc chaque image doit **se raccorder à gauche et à droite** avec elle-même.

Les images de départ sont dessinées par `tools/make_facades.py`. Pour plus de réalisme, remplace-les par des images générées dans ChatGPT ou Gemini.

## Marche à suivre

1. Colle le **prompt commun** puis **un** prompt de tuile dans ChatGPT (ou Gemini).
2. Télécharge l'image et renomme-la exactement comme indiqué (`etage-1.png`, `porte-2.png`…).
3. Range-la dans `web/assets/facades/sources/` (jpg, png ou webp).
4. Relance `python tools/make_facades.py`. Pas besoin de reconstruire la carte : recharge simplement la page du jeu.

Tu peux remplacer une seule tuile ou les 16. Les autres gardent leur dessin par défaut.

## Prompt commun (à coller avant chaque prompt de tuile)

> Photographie de façade d'immeuble à Nabeul, Tunisie, vue **strictement de face, orthographique**, sans perspective. Cadre **carré**, qui montre **exactement une travée d'environ 3,3 m de large et un seul étage d'environ 3,2 m de haut** : le mur remplit toute l'image, du bas du plancher au bas du plancher suivant. Le motif doit pouvoir **se répéter à gauche et à droite sans raccord visible** : rien de coupé sur les bords latéraux sauf l'enduit. Lumière plate de jour nuageux, **sans ombre portée** ni soleil direct. **Aucune personne, voiture, texte, enseigne lisible, logo ni plaque d'immeuble.** Style photo réaliste, couleurs naturelles, légère usure du temps.

## Prompts par tuile

| Fichier | Prompt |
|---|---|
| `etage-1` | Mur enduit à la chaux blanc cassé, une fenêtre rectangulaire centrée avec volets persiennés bleu méditerranée, grille en fer forgé simple. |
| `etage-2` | Mur blanc, fenêtre centrée avec volets bleu ciel délavés, petit encadrement en relief. |
| `etage-3` | Mur blanc, fenêtre centrée avec grille en fer forgé bleue à motifs de volutes tunisiens, sans volets. |
| `etage-4` | Mur crème légèrement sale, fenêtre centrée en aluminium avec volet roulant à moitié baissé, un climatiseur sous la fenêtre. |
| `etage-5` | Mur blanc, porte-fenêtre centrée avec petit balcon en fer forgé bleu, volets bleus ouverts. |
| `etage-6` | Mur blanc, fenêtre centrée avec volets vert foncé, rebord en pierre. |
| `etage-7` | Mur blanc, porte-fenêtre avec balcon en béton à garde-corps ajouré, volets bleus. |
| `etage-8` | Mur beige sable, petite fenêtre haute avec moucharabieh en bois peint en bleu. |
| `rdc-1` | Rez-de-chaussée : mur blanc avec soubassement gris, petite fenêtre haute avec grille bleue. |
| `rdc-2` | Rez-de-chaussée : mur blanc, fenêtre centrée avec grille fer forgé noire et volets bleus fermés, soubassement en carrelage. |
| `porte-1` | Rez-de-chaussée : grande **porte d'entrée tunisienne en arc**, bois peint en bleu avec **clous noirs décoratifs** formant des motifs, encadrement en pierre blanche. |
| `porte-2` | Rez-de-chaussée : porte d'entrée tunisienne en arc, peinte en jaune ocre avec clous noirs, encadrement en céramique de Nabeul. |
| `boutique-1` | Rez-de-chaussée commerçant : **rideau métallique gris** baissé, légèrement rouillé, sans graffiti ni texte. |
| `boutique-2` | Rez-de-chaussée commerçant : épicerie ouverte, vitrine avec étagères de produits flous, store rayé rouge et blanc, sans texte. |
| `boutique-3` | Rez-de-chaussée commerçant : boutique de **poterie et céramique de Nabeul**, plats colorés exposés en façade, sans texte. |
| `boutique-4` | Rez-de-chaussée commerçant : café, porte vitrée et grande vitre, bandeau peint en vert sans texte. |

## Conseils

- Si l'image n'est pas parfaitement de face, redemande : « redresse en vue orthographique, mur parallèle à l'image ».
- Si les bords gauche et droit ne se raccordent pas, demande : « rends l'image raccordable horizontalement, enduit identique sur les deux bords ».
- `make_facades.py` recadre au centre en carré et redimensionne : pas besoin de retoucher toi-même.
- Images générées par IA pour un usage personnel : vérifie les conditions de l'outil utilisé si tu partages le jeu.
