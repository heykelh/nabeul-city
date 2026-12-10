"""Carte de relief (normal map, convention OpenGL) déduite d'une image : sert pour les façades et les sols."""
import numpy as np
from PIL import Image, ImageFilter


def height_from_facade(rgb):
    """vitres et embrasures sombres = en creux ; volets, grilles et balcons colorés = en saillie ; enduit = plan du mur"""
    a = rgb.astype(np.float32) / 255
    lum = a.max(2)
    sat = lum - a.min(2)
    h = np.full(lum.shape, 0.5, np.float32)
    h -= 0.45 * np.clip((0.35 - lum) / 0.35, 0, 1)          # creux sombres (fenêtres, portes ouvertes)
    h += 0.25 * np.clip((sat - 0.15) / 0.3, 0, 1)           # éléments peints en saillie (volets, auvents)
    return h


def height_from_ground(rgb):
    a = rgb.astype(np.float32) / 255
    return a.mean(2)


def normal_map(h, strength=4.0, blur=1.2):
    im = Image.fromarray((np.clip(h, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur))
    h = np.asarray(im).astype(np.float32) / 255
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-gx, gy, np.ones_like(h)])            # y vers le haut de l'image (OpenGL)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8))
