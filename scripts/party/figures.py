"""Die vier Spielerfiguren der Party-Reels und ihre Posen.

Grundlage ist der freigegebene Entwurf (assets/party/reference_lineup.png). Die Posen in
assets/party/poses/<key>_<pose>.png wurden daraus per Bild-KI (mit Referenzbild) erzeugt
und mit scripts/party/cut_poses.py in Pixel-Sprites (ca. 78 px hoch) zerlegt.
"""
import math
import os

from PIL import Image, ImageDraw

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
POSE_DIR = os.path.join(ROOT, "assets", "party", "poses")

CHARACTERS = [
    {"key": "lumi", "name": "LUMI", "player": 1, "color": (255, 105, 180), "light": (255, 190, 222),
     "dark": (120, 30, 80), "title": "STAR PRINCESS"},
    {"key": "nyx", "name": "NYX", "player": 2, "color": (156, 78, 230), "light": (206, 164, 255),
     "dark": (60, 24, 104), "title": "MOON PRINCESS"},
    {"key": "sol", "name": "SOL", "player": 3, "color": (40, 130, 255), "light": (150, 200, 255),
     "dark": (16, 50, 120), "title": "SKY HERO"},
    {"key": "rex", "name": "REX", "player": 4, "color": (232, 44, 44), "light": (255, 150, 140),
     "dark": (100, 16, 24), "title": "WILD RIVAL"},
]
BY_KEY = {c["key"]: c for c in CHARACTERS}
POSES = ["idle", "wave", "cheer", "run", "sad", "trophy",
         "point", "thumbsup", "fistpump", "shock", "laugh", "sit"]

_cache = {}


def pose(key, name="idle"):
    """Sprite (RGBA) einer Figur in einer Pose."""
    k = (key, name)
    if k not in _cache:
        _cache[k] = Image.open(os.path.join(POSE_DIR, f"{key}_{name}.png")).convert("RGBA")
    return _cache[k]


def squash(img, sx, sy):
    """Skaliert mit festen Fuessen (fuer Hops und Landungen)."""
    nw, nh = max(1, round(img.width * sx)), max(1, round(img.height * sy))
    return img.resize((nw, nh), Image.NEAREST)


def place(canvas, img, cx, bottom):
    """Setzt ein Sprite mittig auf x=cx mit Unterkante auf y=bottom."""
    canvas.alpha_composite(img, (int(cx - img.width / 2), int(bottom - img.height)))


def shadow(canvas, cx, bottom, w, alpha=90):
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse([cx - w / 2, bottom - 2, cx + w / 2, bottom + 2], fill=(0, 0, 0, alpha))


def sparkles(canvas, cx, cy, color, t, radius=30, n=6):
    """Funkel-Sterne in Spielerfarbe um einen Punkt."""
    d = ImageDraw.Draw(canvas)
    for k in range(n):
        a = t * 2.2 + k * 2 * math.pi / n
        r = radius + 3 * math.sin(t * 5 + k)
        x, y = int(cx + math.cos(a) * r), int(cy + math.sin(a) * r * 0.8)
        d.point((x, y), fill=(255, 255, 255))
        arm = 2 if (int(t * 8) + k) % 3 == 0 else 1
        for i in range(1, arm + 1):
            for ox, oy in ((i, 0), (-i, 0), (0, i), (0, -i)):
                d.point((x + ox, y + oy), fill=color)


def pose_sheet(scale=3):
    from font import draw_text
    cw, ch = 60, 96
    sheet = Image.new("RGBA", (cw * len(POSES), ch * len(CHARACTERS) + 12), (32, 28, 60, 255))
    for c, p in enumerate(POSES):
        draw_text(sheet, (c * cw + cw // 2, 3), p.upper(), (230, 230, 255), center=True)
    for r, ch_ in enumerate(CHARACTERS):
        for c, p in enumerate(POSES):
            place(sheet, pose(ch_["key"], p), c * cw + cw // 2, 12 + (r + 1) * ch - 4)
    return sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    pose_sheet().save(sys.argv[1] if len(sys.argv) > 1 else "poses.png")
