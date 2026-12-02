"""Génère les icônes d'écran d'accueil (PWA / iOS) à partir du dessin du logo.

Le dessin reprend app/web/static/logo.svg (fond encre, trois curseurs).
Usage : python tools/gen_icons.py   (nécessite Pillow)
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "app" / "web" / "static" / "icons"
BG = (27, 29, 38)        # #1b1d26
TRACK = (61, 65, 82)     # #3d4152
DOTS = [((58, 34), (232, 197, 71)), ((38, 50), (139, 92, 246)), ((62, 66), (74, 222, 128))]
SS = 4  # suréchantillonnage pour des bords lisses


def draw(size, *, scale, rounded=False):
    """scale : taille (px) d'une unité du viewBox 100 ; dessin centré sur (50, 50)."""
    big = size * SS
    im = Image.new("RGBA" if rounded else "RGB", (big, big), (0, 0, 0, 0) if rounded else BG)
    d = ImageDraw.Draw(im)
    u = scale * SS
    c = big / 2

    def p(x, y):
        return (c + (x - 50) * u, c + (y - 50) * u)

    if rounded:
        d.rounded_rectangle([p(4, 4), p(96, 96)], radius=24 * u, fill=BG)
    w = 6 * u
    for y in (34, 50, 66):
        (x1, yy), (x2, _) = p(26, y), p(74, y)
        d.rectangle([x1, yy - w / 2, x2, yy + w / 2], fill=TRACK)
        for x in (x1, x2):
            d.ellipse([x - w / 2, yy - w / 2, x + w / 2, yy + w / 2], fill=TRACK)
    for (x, y), col in DOTS:
        cx, cy = p(x, y)
        r = 8 * u
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
    return im.resize((size, size), Image.LANCZOS)


def main():
    # « any » (Android, ordinateur) : logo arrondi sur fond transparent.
    for s in (192, 512):
        draw(s, scale=s / 100, rounded=True).save(OUT / f"icon-{s}.png", optimize=True)
    # iOS : carré plein, sans transparence (iOS arrondit lui-même les coins).
    draw(180, scale=180 / 92).save(OUT / "apple-touch-icon.png", optimize=True)
    # « maskable » (Android adaptatif) : dessin dans la zone sûre centrale (80 %).
    for s in (192, 512):
        draw(s, scale=s / 92 * 0.78).save(OUT / f"icon-maskable-{s}.png", optimize=True)


if __name__ == "__main__":
    main()
