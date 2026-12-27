"""Titelbild (Cover) fuer ein Arcade-Rivals-Reel.

Pixel-Look wie das Reel (180x320, 6x hochskaliert auf 1080x1920). Alles Wichtige liegt im
mittleren 3:4-Ausschnitt (y 40..280), den Instagram im Profilraster zeigt.
"""
import math

from figures import CHARACTERS, place, pose, shadow
from font import draw_text, text_width
from PIL import Image, ImageDraw
from render import H, W

INK = (24, 16, 34)
GOLD = (255, 214, 64)
WHITE = (255, 255, 255)

# Spiel -> (Akzentfarbe, Spruch, Posen der vier Figuren)
THEME = {
    "BLOCK STACK": ((90, 200, 255), "STACK OR CRACK!", ["cheer", "point", "shock", "fistpump"]),
    "LIGHT SNAKES": ((60, 255, 170), "DON'T HIT THE LIGHT!", ["run", "shock", "point", "laugh"]),
    "COIN MAZE": ((255, 214, 64), "GRAB ALL THE GOLD!", ["laugh", "cheer", "run", "point"]),
    "QUAD PONG": ((255, 130, 60), "DEFEND YOUR WALL!", ["point", "fistpump", "cheer", "shock"]),
    "BOMB GRID": ((255, 70, 70), "BOOM OR BUST!", ["shock", "laugh", "fistpump", "point"]),
    "SUMO ICE": ((140, 220, 255), "PUSH THEM OFF!", ["fistpump", "laugh", "shock", "point"]),
    "LAVA CLIMB": ((255, 110, 30), "CLIMB OR BURN!", ["cheer", "shock", "fistpump", "run"]),
}
SCALE = 6


def outlined(img, xy, text, color, scale, center=True, edge=INK):
    k = max(1, scale // 2)
    x, y = xy
    for dx in (-k, 0, k):
        for dy in (-k, 0, k + k):   # unten dicker: Pixel-Schlagschatten
            if dx or dy:
                draw_text(img, (x + dx, y + dy), text, edge, scale, center=center)
    draw_text(img, (x, y), text, color, scale, center=center)


def mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def cover_frame(game, res, episode=None):
    accent, slogan, poses = THEME.get(game.NAME, (GOLD, "WHO WINS?", ["cheer", "point", "fistpump", "shock"]))
    img = Image.new("RGBA", (W, H), (22, 18, 44, 255))
    # Hintergrund: eine echte Spielszene, abgedunkelt
    f = min(len(res.states) - 1, int(len(res.states) * 0.45))
    game.draw(img, res.states[f], f, f / 30)
    img.alpha_composite(Image.new("RGBA", (W, H), (14, 10, 30, 165)))
    fx = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(fx)
    # Strahlenkranz hinter den Figuren
    cx, cy = W // 2, 215
    for k in range(18):
        a0 = k * 2 * math.pi / 18
        a1 = a0 + math.pi / 18
        pts = [(cx, cy), (cx + 400 * math.cos(a0), cy + 400 * math.sin(a0)),
               (cx + 400 * math.cos(a1), cy + 400 * math.sin(a1))]
        d.polygon(pts, fill=accent + (105,))
    img.alpha_composite(fx)
    # Leuchten unten
    for r in range(80, 0, -8):
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        box = [cx - r * 1.4, 250 - r * 0.35, cx + r * 1.4, 250 + r * 0.35]
        ImageDraw.Draw(glow).ellipse(box, fill=accent + (22,))
        img.alpha_composite(glow)
    d = ImageDraw.Draw(img)
    # Kopfzeile
    head = "ARCADE RIVALS" + (f"  EP {episode}" if episode else "")
    outlined(img, (W // 2, 44), head, GOLD, 1)
    # Titel, ein Wort pro Zeile, so gross wie moeglich
    words = game.NAME.split()
    y = 58
    for w in words:
        s = 5 if text_width(w, 5) <= W - 14 else 4
        outlined(img, (W // 2, y), w, WHITE if w != words[-1] else mix(accent, WHITE, 0.35), s)
        y += 7 * s + 6
    # Spruch auf Band
    by = y + 2
    d.rectangle([0, by - 3, W, by + 9], fill=accent)
    d.line([(0, by - 4), (W, by - 4)], fill=INK)
    d.line([(0, by + 10), (W, by + 10)], fill=INK)
    draw_text(img, (W // 2, by), slogan, INK, 1, center=True)
    # die vier Figuren gross, leicht versetzt
    order = [0, 3, 1, 2]
    xs = [25, 68, 112, 155]
    for i in order:
        c = CHARACTERS[i]
        sp = pose(c["key"], poses[i])
        sp = sp.resize((int(sp.width * 1.25), int(sp.height * 1.25)), Image.NEAREST)
        bottom = 257 if i in (0, 3) else 254
        shadow(img, xs[i], bottom, 30, 130)
        place(img, sp, xs[i], bottom)
    outlined(img, (W // 2, 262), "WHO WINS?", GOLD, 2)
    return img.convert("RGB")


def save_cover(game, res, path, episode=None):
    img = cover_frame(game, res, episode)
    img.resize((W * SCALE, H * SCALE), Image.NEAREST).save(path, quality=92)
    return path
