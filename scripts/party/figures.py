"""Die vier Spielerfiguren (aus dem freigegebenen Entwurf) mit Posen und Gesichtsausdruecken.

Die Grundsprites liegen in assets/party/<key>.png (native Pixelgroesse, ca. 42x77).
Posen entstehen daraus, damit die Figuren immer exakt gleich aussehen:

  idle    Grundpose (Atmen: 1 px auf/ab)
  blink   Augen zu
  happy   ^^-Augen, offener Mund
  cheer   Sprung mit Streckung, ^^-Augen, Funkeln in Spielerfarbe
  sad     Traenen, Mundwinkel unten, leicht gestaucht
  ready   entschlossener Blick (Augenbrauen)
  shock   grosse Augen, offener Mund
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSETS = os.path.join(ROOT, "assets", "party")

OUTLINE = (34, 22, 40)

CHARACTERS = [
    {"key": "lumi", "name": "LUMI", "player": 1, "color": (255, 105, 180), "light": (255, 190, 222),
     "dark": (150, 40, 100), "trait": "LUCKY",
     "eyes": [(15, 26, 19, 31), (28, 26, 33, 31)], "mouth": (21, 33, 25), "skin": (250, 222, 206)},
    {"key": "nyx", "name": "NYX", "player": 2, "color": (156, 78, 230), "light": (206, 164, 255),
     "dark": (70, 30, 120), "trait": "SLY",
     "eyes": [(11, 27, 16, 32), (25, 27, 30, 32)], "mouth": (18, 34, 21), "skin": (252, 214, 196)},
    {"key": "sol", "name": "SOL", "player": 3, "color": (40, 130, 255), "light": (150, 200, 255),
     "dark": (20, 60, 140), "trait": "BRAVE",
     "eyes": [(10, 28, 14, 31), (24, 28, 28, 31)], "mouth": (17, 35, 22), "skin": (250, 210, 186)},
    {"key": "rex", "name": "REX", "player": 4, "color": (232, 44, 44), "light": (255, 150, 140),
     "dark": (120, 20, 30), "trait": "WILD",
     "eyes": [(10, 30, 14, 34), (24, 30, 28, 34)], "mouth": (17, 37, 23), "skin": (250, 206, 182)},
]
BY_KEY = {c["key"]: c for c in CHARACTERS}
POSES = ["idle", "blink", "happy", "cheer", "sad", "ready", "shock"]

_base_cache = {}


def base(key):
    if key not in _base_cache:
        _base_cache[key] = Image.open(os.path.join(ASSETS, f"{key}.png")).convert("RGBA")
    return _base_cache[key]


def _skin_fill(d, box, skin):
    d.rectangle(box, fill=skin)


def _face(img, c, expr):
    d = ImageDraw.Draw(img)
    skin = c["skin"]
    (lx0, ly0, lx1, ly1), (rx0, ry0, rx1, ry1) = c["eyes"]
    mx0, my, mx1 = c["mouth"]
    mid = (mx0 + mx1) // 2
    if expr == "blink":
        for x0, y0, x1, y1 in c["eyes"]:
            _skin_fill(d, (x0, y0, x1, y1), skin)
            yb = y1 - 1
            d.line([(x0, yb - 1), (x0 + 1, yb), (x1 - 1, yb), (x1, yb - 1)], fill=OUTLINE)
    elif expr in ("happy", "cheer"):
        for x0, y0, x1, y1 in c["eyes"]:
            _skin_fill(d, (x0, y0, x1, y1), skin)
            cx = (x0 + x1) / 2
            yc = (y0 + y1) // 2
            d.line([(x0, yc + 1), (cx, yc - 1), (x1, yc + 1)], fill=OUTLINE, width=1)
        _skin_fill(d, (mx0 - 1, my - 1, mx1 + 1, my + 1), skin)
        d.rectangle([mid - 2, my - 1, mid + 2, my + 1], fill=(150, 36, 56))
        d.line([(mid - 1, my + 1), (mid + 1, my + 1)], fill=(255, 120, 140))
    elif expr == "sad":
        for x0, y0, x1, y1 in c["eyes"]:
            d.line([(x0, y0 - 1), (x1, y0 - 2)] if x0 < mid else [(x0, y0 - 2), (x1, y0 - 1)], fill=OUTLINE)
            d.rectangle([x0 + 1, y1 + 1, x0 + 1, y1 + 3], fill=(110, 180, 255))
            d.point((x0 + 1, y1 + 4), fill=(170, 215, 255))
        _skin_fill(d, (mx0 - 1, my - 1, mx1 + 1, my + 1), skin)
        d.line([(mid - 2, my + 1), (mid - 1, my), (mid + 1, my), (mid + 2, my + 1)], fill=OUTLINE)
    elif expr == "ready":
        d.line([(lx0, ly0 - 1), (lx1, ly0 + 1)], fill=OUTLINE)
        d.line([(rx0, ry0 + 1), (rx1, ry0 - 1)], fill=OUTLINE)
        _skin_fill(d, (mx0 - 1, my - 1, mx1 + 1, my + 1), skin)
        d.line([(mid - 2, my), (mid + 2, my - 1)], fill=OUTLINE)
    elif expr == "shock":
        for x0, y0, x1, y1 in c["eyes"]:
            _skin_fill(d, (x0, y0, x1, y1), skin)
            d.rectangle([x0, y0, x1, y1], fill=OUTLINE)
            d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=(255, 255, 255))
            d.rectangle([(x0 + x1) // 2, (y0 + y1) // 2, (x0 + x1) // 2, (y0 + y1) // 2], fill=OUTLINE)
        _skin_fill(d, (mx0 - 1, my - 1, mx1 + 1, my + 2), skin)
        d.ellipse([mid - 1, my - 1, mid + 2, my + 2], fill=(150, 36, 56))


def _stretch(img, sx, sy):
    w, h = img.size
    nw, nh = max(1, round(w * sx)), max(1, round(h * sy))
    out = Image.new("RGBA", (w + 6, h + 6), (0, 0, 0, 0))
    s = img.resize((nw, nh), Image.NEAREST)
    out.alpha_composite(s, ((w + 6 - nw) // 2, h + 6 - nh))  # Fuesse bleiben unten
    return out


def _pad(img):
    out = Image.new("RGBA", (img.width + 6, img.height + 6), (0, 0, 0, 0))
    out.alpha_composite(img, (3, 6))
    return out


def figure(key, pose="idle", t=0.0):
    """Figur in Pose; t (Sekunden) steuert Animationen wie Atmen oder Sprung.
    Rueckgabe: (Bild, y-Versatz). Bild ist etwas groesser als das Grundsprite (Rand fuer Effekte),
    Fuesse unten buendig."""
    c = BY_KEY[key]
    img = base(key).copy()
    expr = pose if pose in ("blink", "happy", "cheer", "sad", "ready", "shock") else None
    if expr:
        _face(img, c, expr)
    dy = 0
    if pose in ("idle", "blink", "ready", "happy"):
        img = _pad(img)
        dy = -1 if math.sin(t * 2 * math.pi * 0.9) > 0.3 else 0
    elif pose == "cheer":
        ph = (t * 1.6) % 1.0
        hop = math.sin(ph * math.pi)
        if ph < 0.12:
            img = _stretch(img, 1.08, 0.92)
        elif hop > 0.5:
            img = _stretch(img, 0.95, 1.05)
        else:
            img = _pad(img)
        dy = -round(hop * 10)
    elif pose == "sad":
        img = _stretch(img, 1.03, 0.97)
        dy = 1
    else:
        img = _pad(img)
    return img, dy


def sparkles(img, cx, cy, color, t, radius=26, n=6):
    """Kleine Funkel-Sterne in Spielerfarbe um einen Punkt."""
    d = ImageDraw.Draw(img)
    for k in range(n):
        a = t * 2.2 + k * 2 * math.pi / n
        r = radius + 3 * math.sin(t * 5 + k)
        x, y = int(cx + math.cos(a) * r), int(cy + math.sin(a) * r * 0.8)
        big = (int(t * 8) + k) % 3 == 0
        d.point((x, y), fill=(255, 255, 255))
        for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            d.point((x + ox, y + oy), fill=color)
        if big:
            for ox, oy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                d.point((x + ox, y + oy), fill=color)


def pose_sheet(scale=6):
    cell_w, cell_h = 56, 92
    sheet = Image.new("RGBA", (len(POSES) * cell_w, len(CHARACTERS) * cell_h + 14), (28, 24, 52, 255))
    from font import draw_text
    for col, pose in enumerate(POSES):
        draw_text(sheet, (col * cell_w + cell_w // 2, 3), pose, (230, 230, 255), center=True)
    for row, c in enumerate(CHARACTERS):
        for col, pose in enumerate(POSES):
            t = 0.3 if pose == "cheer" else 0.0
            img, dy = figure(c["key"], pose, t)
            x = col * cell_w + (cell_w - img.width) // 2
            y = 14 + row * cell_h + (cell_h - img.height) + dy - 2
            sheet.alpha_composite(img, (x, y))
            if pose == "cheer":
                sparkles(sheet, x + img.width // 2, y + 30, c["color"], 0.4)
    return sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    pose_sheet().save(sys.argv[1] if len(sys.argv) > 1 else "poses.png")
