"""Die vier Party-Figuren als Pixel-Sprites (24x30, Chibi-Proportionen).

Jede Figur hat eine feste Farbe, die sie in jedem Minispiel traegt:
P1 Lumi (pink), P2 Nyx (lila), P3 Sol (blau), P4 Rex (rot).

Posen: idle (2 Frames), run (4), jump, win (2), lose. Die Figuren werden aus
Grundformen gezeichnet; ein Umriss-Durchgang am Ende gibt den typischen
dicken, dunklen Pixel-Rand.
"""
from PIL import Image, ImageDraw

W, H = 24, 30
SKIN = (255, 216, 186)
SKIN_SHADE = (236, 176, 150)
BLUSH = (255, 150, 160)
OUTLINE = (34, 24, 40)
WHITE = (255, 255, 255)
EYE_DARK = (40, 30, 50)

CHARACTERS = [
    {"key": "lumi", "name": "LUMI", "player": 1, "color": (255, 105, 180), "light": (255, 190, 220),
     "trait": "LUCKY", "hair": (222, 222, 236), "hair_shade": (172, 172, 198), "eyes": (225, 60, 140)},
    {"key": "nyx", "name": "NYX", "player": 2, "color": (156, 78, 230), "light": (205, 160, 255),
     "trait": "SLY", "hair": (38, 32, 56), "hair_shade": (24, 20, 36), "eyes": (170, 80, 255)},
    {"key": "sol", "name": "SOL", "player": 3, "color": (56, 140, 255), "light": (150, 200, 255),
     "trait": "BRAVE", "hair": (150, 86, 44), "hair_shade": (110, 60, 30), "eyes": EYE_DARK},
    {"key": "rex", "name": "REX", "player": 4, "color": (232, 52, 52), "light": (255, 150, 140),
     "trait": "WILD", "hair": (30, 26, 34), "hair_shade": (18, 14, 22), "eyes": (220, 30, 40)},
]
BY_KEY = {c["key"]: c for c in CHARACTERS}


def _shade(rgb, f):
    return tuple(max(0, min(255, int(v * f))) for v in rgb)


def _outline(img):
    """Transparente Pixel neben gefuellten Pixeln werden zum dunklen Rand."""
    px = img.load()
    out = img.copy()
    opx = out.load()
    for y in range(H):
        for x in range(W):
            if px[x, y][3]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and px[nx, ny][3] and px[nx, ny][:3] != OUTLINE:
                    opx[x, y] = OUTLINE + (255,)
                    break
    return out


def _legs(d, c, pose, frame, by):
    pants = {"lumi": WHITE, "nyx": (40, 30, 56), "sol": (52, 56, 86), "rex": (36, 30, 40)}[c["key"]]
    shoe = {"lumi": c["color"], "nyx": (30, 24, 40), "sol": (240, 240, 240), "rex": (20, 18, 24)}[c["key"]]
    if pose == "jump":
        d.rectangle([8, 23 + by, 10, 25 + by], fill=pants)
        d.rectangle([13, 23 + by, 15, 25 + by], fill=pants)
        d.rectangle([7, 25 + by, 10, 26 + by], fill=shoe)
        d.rectangle([13, 25 + by, 16, 26 + by], fill=shoe)
        return
    if pose == "run":
        offs = [(-2, 0, 1, -1), (0, -1, 0, 0), (1, -1, -2, 0), (0, 0, 0, -1)][frame % 4]
    else:
        offs = (0, 0, 0, 0)
    lx, ly, rx, ry = offs
    d.rectangle([8 + lx, 24 + ly, 10 + lx, 27 + ly], fill=pants)
    d.rectangle([13 + rx, 24 + ry, 15 + rx, 27 + ry], fill=pants)
    d.rectangle([7 + lx, 27 + ly, 10 + lx, 28 + ly], fill=shoe)
    d.rectangle([13 + rx, 27 + ry, 16 + rx, 28 + ry], fill=shoe)


def _body(d, c, by):
    k = c["key"]
    if k == "lumi":
        d.polygon([(8, 16 + by), (15, 16 + by), (18, 24 + by), (5, 24 + by)], fill=c["color"])
        d.rectangle([5, 23 + by, 18, 24 + by], fill=WHITE)
        d.rectangle([10, 17 + by, 13, 18 + by], fill=WHITE)
        d.point([(11, 17 + by), (12, 17 + by)], fill=c["color"])
    elif k == "nyx":
        d.polygon([(8, 16 + by), (15, 16 + by), (18, 24 + by), (5, 24 + by)], fill=(70, 34, 110))
        d.rectangle([8, 16 + by, 15, 19 + by], fill=c["color"])
        for x in range(5, 19, 2):
            d.point((x, 24 + by), fill=(24, 18, 32))
        d.line([(11, 17 + by), (12, 19 + by)], fill=(24, 18, 32))
        d.line([(12, 17 + by), (11, 19 + by)], fill=(24, 18, 32))
    elif k == "sol":
        d.rectangle([7, 16 + by, 16, 23 + by], fill=c["color"])
        d.rectangle([10, 16 + by, 13, 23 + by], fill=WHITE)
        d.line([(9, 16 + by), (9, 23 + by)], fill=_shade(c["color"], 0.75))
        d.line([(14, 16 + by), (14, 23 + by)], fill=_shade(c["color"], 0.75))
    else:  # rex
        d.rectangle([7, 16 + by, 16, 23 + by], fill=c["color"])
        d.rectangle([10, 16 + by, 13, 22 + by], fill=(30, 26, 34))
        d.rectangle([7, 22 + by, 16, 23 + by], fill=(30, 26, 34))
        d.point([(8, 18 + by), (15, 19 + by)], fill=(255, 220, 60))


def _arms(d, c, pose, frame, by):
    k = c["key"]
    sleeve = {"lumi": c["color"], "nyx": c["color"], "sol": c["color"], "rex": c["color"]}[k]
    hand = (30, 26, 34) if k == "rex" else SKIN
    if pose == "win" or pose == "jump":
        up = 0 if (pose == "win" and frame % 2 == 0) else 1
        d.rectangle([4, 12 + by + up, 6, 17 + by], fill=sleeve)
        d.rectangle([17, 12 + by + up, 19, 17 + by], fill=sleeve)
        d.rectangle([4, 10 + by + up, 6, 11 + by + up], fill=hand)
        d.rectangle([17, 10 + by + up, 19, 11 + by + up], fill=hand)
        return
    swing = [1, 0, -1, 0][frame % 4] if pose == "run" else 0
    if pose == "lose":
        swing = 0
    d.rectangle([5, 17 + by + swing, 6, 21 + by + swing], fill=sleeve)
    d.rectangle([17, 17 + by - swing, 18, 21 + by - swing], fill=sleeve)
    d.rectangle([5, 22 + by + swing, 6, 22 + by + swing], fill=hand)
    d.rectangle([17, 22 + by - swing, 18, 22 + by - swing], fill=hand)


def _back(d, c, by):
    k = c["key"]
    if k == "lumi":  # kleine Engelsfluegel
        d.polygon([(6, 17 + by), (0, 13 + by), (1, 20 + by), (6, 21 + by)], fill=WHITE)
        d.polygon([(17, 17 + by), (23, 13 + by), (22, 20 + by), (17, 21 + by)], fill=WHITE)
        d.point([(2, 16 + by), (21, 16 + by)], fill=(225, 230, 245))
    elif k == "nyx":  # lange Haare hinten, lila Spitzen
        d.rectangle([3, 8 + by, 20, 23 + by], fill=c["hair"])
        d.rectangle([3, 21 + by, 20, 23 + by], fill=c["color"])
    elif k == "sol":  # Schal-Ende weht nach hinten
        d.polygon([(7, 16 + by), (1, 18 + by), (0, 21 + by), (7, 18 + by)], fill=c["color"])


def _head(d, c, by):
    d.ellipse([4, 3 + by, 19, 16 + by], fill=SKIN)
    d.line([(6, 15 + by), (17, 15 + by)], fill=SKIN_SHADE)


def _face(d, c, pose, by):
    ey = 10 + by
    if pose == "lose":
        for x0 in (7, 14):
            d.line([(x0, ey - 1), (x0 + 2, ey + 1)], fill=EYE_DARK)
            d.line([(x0 + 2, ey - 1), (x0, ey + 1)], fill=EYE_DARK)
        d.line([(11, ey + 4), (12, ey + 4)], fill=EYE_DARK)
        d.point([(10, ey + 5), (13, ey + 5)], fill=EYE_DARK)
        d.point((7, ey + 3), fill=(120, 190, 255))
        return
    if pose == "win":
        d.line([(8, ey + 1), (9, ey)], fill=EYE_DARK)
        d.line([(9, ey), (10, ey + 1)], fill=EYE_DARK)
        d.line([(14, ey + 1), (15, ey)], fill=EYE_DARK)
        d.line([(15, ey), (16, ey + 1)], fill=EYE_DARK)
        d.rectangle([10, ey + 3, 13, ey + 4], fill=(150, 40, 60))
        d.line([(11, ey + 4), (12, ey + 4)], fill=(255, 120, 130))
    else:
        for x0 in (8, 14):
            d.rectangle([x0, ey - 1, x0 + 1, ey + 1], fill=c["eyes"])
            d.point((x0, ey - 1), fill=WHITE)
        if c["key"] in ("nyx", "rex"):  # schmale, freche Augen
            d.line([(8, ey - 2), (9, ey - 1)], fill=EYE_DARK)
            d.line([(15, ey - 1), (16, ey - 2)], fill=EYE_DARK)
            d.line([(11, ey + 3), (13, ey + 2)], fill=EYE_DARK)  # schiefes Grinsen
        else:
            d.line([(11, ey + 3), (12, ey + 3)], fill=EYE_DARK)
    d.point([(7, ey + 2), (16, ey + 2)], fill=BLUSH)


def _hair(d, c, by):
    k, h, hs = c["key"], c["hair"], c["hair_shade"]
    if k == "lumi":
        d.ellipse([1, 1 + by, 6, 6 + by], fill=h)  # Dutts
        d.ellipse([17, 1 + by, 22, 6 + by], fill=h)
        d.chord([4, 3 + by, 19, 12 + by], 180, 360, fill=h)
        d.rectangle([4, 7 + by, 5, 13 + by], fill=h)
        d.rectangle([18, 7 + by, 19, 13 + by], fill=h)
        for x in range(6, 18, 3):  # Pony
            d.polygon([(x, 7 + by), (x + 3, 7 + by), (x + 1, 9 + by)], fill=h)
        d.point([(2, 2 + by), (18, 2 + by)], fill=WHITE)
        d.rectangle([5, 4 + by, 6, 5 + by], fill=c["color"])  # Schleifen
        d.rectangle([17, 4 + by, 18, 5 + by], fill=c["color"])
        d.polygon([(10, 0 + by), (11, 1 + by), (12, 0 + by), (13, 1 + by), (13, 3 + by),
                   (10, 3 + by)], fill=c["color"])  # Herz-Kroenchen
        d.point((11, 2 + by), fill=WHITE)
    elif k == "nyx":
        d.chord([4, 2 + by, 19, 14 + by], 180, 360, fill=h)
        d.rectangle([4, 7 + by, 18, 8 + by], fill=h)  # gerader Pony
        d.rectangle([3, 7 + by, 5, 16 + by], fill=h)
        d.rectangle([18, 7 + by, 20, 16 + by], fill=h)
        d.point([(9, 4 + by), (10, 4 + by)], fill=_shade(c["color"], 0.8))
        d.polygon([(1, 4 + by), (4, 5 + by), (4, 8 + by), (2, 7 + by)], fill=c["color"])  # Fledermaus
        d.polygon([(22, 4 + by), (19, 5 + by), (19, 8 + by), (21, 7 + by)], fill=c["color"])
        d.arc([9, 0 + by, 14, 4 + by], 100, 300, fill=(255, 238, 150))  # Mond-Tiara
        d.point((11, 0 + by), fill=(255, 238, 150))
    elif k == "sol":
        d.chord([3, 2 + by, 20, 15 + by], 180, 360, fill=h)
        for x, top in ((4, 2), (8, 0), (12, 1), (16, 0), (19, 3)):  # Strubbel
            d.polygon([(x, 6 + by), (x + 2, top + by), (x + 4, 6 + by)], fill=h)
        d.rectangle([4, 6 + by, 19, 8 + by], fill=(120, 120, 130))  # Fliegerbrille
        d.rectangle([7, 5 + by, 10, 8 + by], fill=(150, 220, 255))
        d.rectangle([13, 5 + by, 16, 8 + by], fill=(150, 220, 255))
        d.point([(8, 6 + by), (14, 6 + by)], fill=WHITE)
        d.rectangle([7, 15 + by, 16, 17 + by], fill=c["color"])  # Schal
    else:  # rex
        d.chord([4, 3 + by, 19, 14 + by], 180, 360, fill=h)
        for x, top in ((5, 1), (8, 0), (11, -1), (14, 0), (16, 2)):
            d.polygon([(x, 7 + by), (x + 2, top + by), (x + 4, 7 + by)], fill=h)
            d.point((x + 2, top + 1 + by), fill=c["color"])  # rote Spitzen
        d.rectangle([5, 7 + by, 18, 8 + by], fill=h)
        horn = (200, 200, 190)
        d.polygon([(4, 7 + by), (1, 1 + by), (2, 1 + by), (6, 5 + by)], fill=horn)  # Hoerner
        d.polygon([(19, 7 + by), (22, 1 + by), (21, 1 + by), (17, 5 + by)], fill=horn)


def make_sprite(key, pose="idle", frame=0):
    c = BY_KEY[key]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    by = 0
    if pose == "idle":
        by = frame % 2
    elif pose == "run":
        by = [0, -1, 0, -1][frame % 4]
    elif pose == "lose":
        by = 1
    elif pose == "jump":
        by = -1
    _back(d, c, by)
    _legs(d, c, pose, frame, 0 if pose != "jump" else by)
    _body(d, c, by)
    _arms(d, c, pose, frame, by)
    _head(d, c, by)
    _face(d, c, pose, by)
    _hair(d, c, by)
    return _outline(img)


def sprite_sheet(scale=8):
    """Uebersicht aller Figuren und Posen (fuer die Vorschau)."""
    poses = [("idle", 0), ("run", 0), ("run", 1), ("run", 2), ("jump", 0), ("win", 0), ("lose", 0)]
    sheet = Image.new("RGBA", (len(poses) * (W + 4) + 4, len(CHARACTERS) * (H + 4) + 4), (250, 246, 236, 255))
    for row, c in enumerate(CHARACTERS):
        for col, (pose, fr) in enumerate(poses):
            sheet.alpha_composite(make_sprite(c["key"], pose, fr), (4 + col * (W + 4), 4 + row * (H + 4)))
    return sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST)


if __name__ == "__main__":
    import sys
    sprite_sheet().save(sys.argv[1] if len(sys.argv) > 1 else "sprites.png")
