# ruff: noqa: E501
"""Gemeinsames Geruest fuer alle Minispiel-Reels.

Ein Reel besteht aus:
  Intro (immer gleich, intro.py) -> Spieltitel -> 3-2-1-GO -> Spiel -> Siegerbildschirm

Bildaufbau waehrend des Spiels (180x320):
  0..15     Titelleiste (Spielname, Zeit/Status)
  16..271   Spielfeld (FIELD_X0..FIELD_X1, FIELD_Y0..FIELD_Y1)
  272..319  Spielerleiste: vier Gesichter; bei Reaktionen ploppen sie hoch, mit Sprechblase

Ein Spiel liefert ein SimResult: Zustand je Frame (30 fps), Ereignisse, Rangliste.
Der Sieger wird vorher fair ausgelost (jeder 25 %), danach wird ein Spielverlauf (Seed)
gesucht, in dem genau dieser Spieler gewinnt und der spannend ist.
"""
import math
import os
import random
import sys
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
import intro  # noqa: E402
from audio import SR, Track, freq, noise, tone  # noqa: E402
from figures import CHARACTERS, place, pose, shadow, sparkles, squash  # noqa: E402
from font import draw_text, text_width  # noqa: E402
from render import FPS, H, W, write_video  # noqa: E402

INK = (24, 16, 34)
WHITE = (255, 255, 255)
GOLD = (255, 214, 64)
GREY = (120, 116, 140)
BG = (22, 18, 44)

TOP_H = 16
STRIP_Y = 272
FIELD_X0, FIELD_X1 = 0, W
FIELD_Y0, FIELD_Y1 = TOP_H, STRIP_Y
FIELD_W, FIELD_H = FIELD_X1 - FIELD_X0, FIELD_Y1 - FIELD_Y0  # 180 x 256

TITLE_S = 2.2
COUNT_S = 1.6
RESULT_S = 6.5

# Reaktionen -> Gesichtsausdruck (Pose) und moegliche Woerter
REACTIONS = {
    "good": ("laugh", ["YES!", "HAHA", "NICE!", "WOO!"]),
    "cheer": ("fistpump", ["GO!", "YEAH!", "WOO!"]),
    "bad": ("shock", ["NO!", "OOPS", "EEK!", "WHAT?"]),
    "out": ("sad", ["NOOO", "BYE..", "UGH.."]),
    "smug": ("point", ["HEHE", "EASY", "GOTCHA"]),
}
PRIORITY = {"out": 4, "good": 3, "smug": 2, "bad": 2, "cheer": 1}


@dataclass
class SimResult:
    states: list                      # Zustand je Frame (vom Spiel frei definiert)
    events: list                      # (frame, player|None, reaction|None, sfx|None)
    ranking: list                     # Spielerindizes, Platz 1 zuerst
    stats: list                       # Text je Spieler fuer den Siegerbildschirm, z.B. "12 COINS"
    slow: tuple = None                # (f0, f1): Frames in Zeitlupe (halbes Tempo)
    finish_text: str = "FINISH!"
    meta: dict = field(default_factory=dict)

    @property
    def winner(self):
        return self.ranking[0]

    @property
    def seconds(self):
        return len(self.states) / FPS


def lighten(c, k=0.4):
    return tuple(int(v + (255 - v) * k) for v in c)


# Augen-Stil je Figur, wie online waehlbar: 0 klassisch, 1 Kulleraugen, 2 grimmig, 3 Sonnenbrille
EYES = {"lumi": 1, "nyx": 0, "sol": 3, "rex": 2}


def eyes(d, i, pts, fx=0):
    """Zwei Augen im Stil der Figur i an den Punkten pts=[(x, y), (x, y)] (Blick nach links: fx < 0)."""
    style = EYES[CHARACTERS[i]["key"]]
    pts = [(int(round(x)), int(round(y))) for x, y in pts]
    back = 1 if fx < 0 else 0
    for s, (ex, ey) in zip((-1, 1), pts):
        if style == 1:     # grosse Kulleraugen
            d.rectangle([ex - 1, ey - 2, ex + 1, ey + 1], fill=WHITE)
            d.rectangle([ex - back, ey - 1, ex - back, ey], fill=INK)
        elif style == 2:   # grimmig: Braue schraeg nach innen
            d.rectangle([ex - 1, ey - 1, ex, ey + 1], fill=WHITE)
            d.point((ex - back, ey), fill=INK)
            inner = ex + (1 if s < 0 else -1)
            d.line([(ex - 1 if s < 0 else ex + 1, ey - 3), (inner, ey - 2)], fill=INK)
        elif style == 3:   # Sonnenbrille
            d.rectangle([ex - 2, ey - 1, ex + 1, ey + 1], fill=INK)
            d.point((ex - 1, ey - 1), fill=(138, 132, 168))
        else:              # klassisch
            d.rectangle([ex - 1, ey - 1, ex, ey + 1], fill=WHITE)
            d.point((ex - back, ey), fill=INK)
    if style == 3:
        (x0, y0), (x1, y1) = sorted(pts)
        d.line([(x0, y0 - 1), (x1, y1 - 1)], fill=INK)


def darken(c, k=0.5):
    return tuple(int(v * (1 - k)) for v in c)


def ease_out_back(x):
    c = 1.70158
    x = min(max(x, 0.0), 1.0) - 1
    return 1 + (c + 1) * x ** 3 + c * x ** 2


# ---------------------------------------------------------------- Gesichter
_faces = {}


def face(key, expr="idle", grey=False):
    """Kopf-Ausschnitt (40x40) einer Figur mit Ausdruck aus den Posen."""
    k = (key, expr, grey)
    if k not in _faces:
        s = pose(key, expr)
        a = np.array(s)[:, :, 3] > 0
        rows = a[8:30]
        cx = int(np.average(np.arange(s.width), weights=rows.sum(0)))
        crop = s.crop((cx - 20, 0, cx + 20, 40))
        if grey:
            arr = np.array(crop).astype(float)
            g = arr[:, :, :3].mean(2, keepdims=True) * 0.55 + 30
            arr[:, :, :3] = g
            crop = Image.fromarray(arr.astype(np.uint8), "RGBA")
        _faces[k] = crop
    return _faces[k]


class Popups:
    """Plant die Gesichts-Reaktionen aus den Spielereignissen (max. eine je Spieler gleichzeitig)."""

    DUR = int(1.3 * FPS)
    GAP = int(1.7 * FPS)

    def __init__(self, events, seed=0):
        rng = random.Random(seed)
        self.items = []  # (start, end, player, reaction, word)
        last = {}
        for f, p, react, _sfx in sorted(events, key=lambda e: (e[0], -PRIORITY.get(e[2], 0))):
            if p is None or react is None:
                continue
            prev = last.get(p)
            if prev and f < prev[1] + self.GAP // 3 and PRIORITY[react] <= PRIORITY[prev[3]]:
                continue
            if prev and f < prev[0] + self.GAP and react != "out":
                continue
            if prev and prev[1] > f:  # wichtigeres Ereignis verdraengt das laufende
                self.items.remove(prev)
                prev = (prev[0], f, prev[2], prev[3], prev[4])
                self.items.append(prev)
            word = rng.choice(REACTIONS[react][1])
            item = (f, f + self.DUR, p, react, word)
            self.items.append(item)
            last[p] = item

    def active(self, f, p):
        for it in self.items:
            if it[2] == p and it[0] <= f < it[1]:
                return it
        return None


def player_strip(img, f, popups, alive, values, t):
    """Untere Leiste mit den vier Gesichtern; reagierende Gesichter ploppen hoch."""
    d = ImageDraw.Draw(img)
    d.rectangle([0, STRIP_Y, W, H], fill=INK)
    d.line([(0, STRIP_Y), (W, STRIP_Y)], fill=(60, 50, 90))
    for i, c in enumerate(CHARACTERS):
        x0 = i * 45
        it = popups.active(f, i) if popups else None
        is_alive = alive[i]
        expr = "sad" if not is_alive else "idle"
        lift, word, react = 0, None, None
        if it:
            react = it[3]
            expr = REACTIONS[react][0]
            p = (f - it[0]) / 6
            q = (it[1] - f) / 5
            lift = int(16 * min(ease_out_back(min(p, 1.0)), 1.15 if p < 1 else 1.0, min(q, 1.0)))
            word = it[4]
        fy = STRIP_Y + 3 - lift
        frame_col = c["color"] if is_alive or it else GREY
        if it and react in ("good", "cheer", "smug"):
            frame_col = GOLD if (f // 3) % 2 else c["color"]
        elif it and react == "bad":
            frame_col = WHITE if (f // 3) % 2 else c["color"]
        d.rectangle([x0 + 1, fy - 1, x0 + 43, fy + 33], fill=frame_col)
        d.rectangle([x0 + 2, fy, x0 + 42, fy + 32], fill=c["dark"] if (is_alive or it) else (40, 38, 52))
        fc = face(c["key"], expr, grey=not is_alive and not it)
        crop_h = 32
        img.alpha_composite(fc.crop((0, 40 - crop_h - 2, 40, 38)), (x0 + 2, fy))
        if not is_alive and not it:
            d.line([(x0 + 6, fy + 4), (x0 + 38, fy + 28)], fill=(220, 40, 40), width=2)
            d.line([(x0 + 38, fy + 4), (x0 + 6, fy + 28)], fill=(220, 40, 40), width=2)
        # Nummer + Wert
        d.rectangle([x0 + 1, 308, x0 + 43, 318], fill=INK)
        d.rectangle([x0 + 1, 309, x0 + 9, 317], fill=c["color"] if is_alive else GREY)
        draw_text(img, (x0 + 5, 310), str(i + 1), WHITE, center=True)
        draw_text(img, (x0 + 27, 310), values[i], c["light"] if is_alive else GREY, center=True)
        if word:
            _bubble(img, x0 + 22, fy - 4, word, react)


def _bubble(img, cx, bottom, word, react):
    d = ImageDraw.Draw(img)
    tw = text_width(word)
    x0 = max(1, min(W - tw - 7, cx - tw // 2 - 3))
    y0 = bottom - 11
    col = {"good": GOLD, "cheer": GOLD, "smug": (255, 170, 80), "bad": WHITE, "out": (170, 190, 255)}[react]
    d.rectangle([x0 - 1, y0 - 1, x0 + tw + 6, y0 + 10], fill=INK)
    d.rectangle([x0, y0, x0 + tw + 5, y0 + 9], fill=col)
    d.polygon([(cx - 2, y0 + 10), (cx + 2, y0 + 10), (cx, y0 + 13)], fill=col)
    draw_text(img, (x0 + 3, y0 + 1), word, INK)


def top_bar(img, title, right=""):
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, TOP_H - 1], fill=INK)
    d.line([(0, TOP_H - 1), (W, TOP_H - 1)], fill=(60, 50, 90))
    draw_text(img, (4, 4), title, GOLD)
    if right:
        draw_text(img, (W - 4 - text_width(right), 4), right, WHITE)


def stars(img, t, area=None, n=40):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = area or (0, 0, W, H)
    for k in range(n):
        x = x0 + (k * 53 + 17) % (x1 - x0)
        y = y0 + (k * 97 + int(t * (3 + k % 4) * 3)) % (y1 - y0)
        tw = (math.sin(t * 3 + k * 1.7) + 1) / 2
        v = int(60 + 110 * tw)
        d.point((x, y), fill=(v, v, min(255, v + 40)))


# ---------------------------------------------------------------- Titel, Countdown, Ergebnis
def title_frame(t, game):
    img = Image.new("RGBA", (W, H), BG + (255,))
    stars(img, t + 6, n=60)
    d = ImageDraw.Draw(img)
    # Streifen-Band
    p = ease_out_back(t / 0.35)
    band_h = int(70 * min(p, 1.1))
    d.rectangle([0, 120 - band_h // 2, W, 120 + band_h // 2], fill=INK)
    for k in range(-2, W // 10 + 3):
        xs = k * 10 + int(t * 30) % 10
        d.line([(xs, 120 - band_h // 2), (xs + 8, 120 - band_h // 2)], fill=GOLD)
        d.line([(xs, 120 + band_h // 2), (xs + 8, 120 + band_h // 2)], fill=GOLD)
    if t > 0.15:
        draw_text(img, (W // 2, 96), f"GAME {game.NO}", lighten(GOLD, 0.2), 1, center=True)
        s = 3 if text_width(game.NAME, 3) <= W - 8 else 2
        slide = int((1 - ease_out_back((t - 0.15) / 0.35)) * 200)
        draw_text(img, (W // 2 + slide + 1, 110 + 2), game.NAME, INK, s, center=True)
        draw_text(img, (W // 2 + slide, 110), game.NAME, WHITE, s, center=True)
    if t > 0.6:
        draw_text(img, (W // 2, 140), game.RULE, (200, 200, 230), 1, center=True)
    # die vier Spieler klein unten, hopsend
    for i, c in enumerate(CHARACTERS):
        q = (t - 0.4 - i * 0.12) / 0.3
        if q <= 0:
            continue
        sp = pose(c["key"], "fistpump" if i % 2 else "cheer")
        hop = abs(math.sin(t * 6 + i))
        cx = 24 + i * 44
        bottom = 250 - int(hop * 8) + int((1 - min(1, ease_out_back(q))) * 80)
        shadow(img, cx, 250, 26)
        place(img, sp, cx, bottom)
    if t < 0.12:
        img.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(255 * (1 - t / 0.12)))))
    return img


def countdown_overlay(img, t):
    """3-2-1-GO ueber dem eingefrorenen Startbild; t in [0, COUNT_S)."""
    step = COUNT_S / 4
    k = int(t / step)
    p = (t - k * step) / step
    txt = ["3", "2", "1", "GO!"][min(k, 3)]
    s = 6 if k < 3 else 5
    grow = ease_out_back(p * 2.5)
    s = max(1, int(s * min(grow, 1.0)))
    col = GOLD if k < 3 else (120, 255, 140)
    cy = FIELD_Y0 + FIELD_H // 2 - s * 4
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 90 if k < 3 else int(90 * (1 - p))))
    img.alpha_composite(ov)
    draw_text(img, (W // 2 + s // 2 + 1, cy + s), txt, INK, s, center=True)
    draw_text(img, (W // 2, cy), txt, col, s, center=True)


def finish_overlay(img, t, text):
    p = ease_out_back(t / 0.3)
    s = 3
    y = FIELD_Y0 + FIELD_H // 2 - 10
    d = ImageDraw.Draw(img)
    bh = int(14 * min(p, 1.1))
    d.rectangle([0, y + 10 - bh, W, y + 10 + bh], fill=INK)
    d.line([(0, y + 10 - bh), (W, y + 10 - bh)], fill=GOLD)
    d.line([(0, y + 10 + bh), (W, y + 10 + bh)], fill=GOLD)
    if p > 0.5:
        draw_text(img, (W // 2 + 1, y + 5), text, INK, s, center=True)
        draw_text(img, (W // 2, y + 3), text, WHITE, s, center=True)


def result_frame(t, res, game):
    img = Image.new("RGBA", (W, H), BG + (255,))
    stars(img, t, n=50)
    d = ImageDraw.Draw(img)
    win = CHARACTERS[res.winner]
    # Strahlen hinter dem Sieger
    cx, cy = W // 2, 96
    rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    for k in range(12):
        a = t * 0.6 + k * math.pi / 6
        pts = [(cx, cy), (cx + math.cos(a) * 160, cy + math.sin(a) * 160),
               (cx + math.cos(a + 0.18) * 160, cy + math.sin(a + 0.18) * 160)]
        rd.polygon(pts, fill=win["color"] + (55,))
    img.alpha_composite(rays)
    draw_text(img, (W // 2, 10), "WINNER", GOLD, 2, center=True)
    # Sieger gross (2x) mit Pokal, springt
    sp = pose(win["key"], "trophy" if (t % 2.4) < 1.6 else "cheer")
    sp2 = sp.resize((sp.width * 2, sp.height * 2), Image.NEAREST)
    hop = abs(math.sin(t * 3.2)) if t > 0.4 else 0
    drop = int((1 - min(1, ease_out_back(t / 0.45))) * -160)
    shadow(img, cx, 182, 50, 110)
    place(img, sp2, cx, 182 - int(hop * 10) + drop)
    sparkles(img, cx, 110, win["light"], t, radius=56, n=8)
    if t > 0.5:
        txt = f"{win['name']} WINS!"
        s = 3 if text_width(txt, 3) < W - 4 else 2
        draw_text(img, (W // 2 + 1, 190), txt, INK, s, center=True)
        draw_text(img, (W // 2, 188), txt, win["color"], s, center=True)
    # Rangliste
    pts = [3, 2, 1, 0]
    for r, p in enumerate(res.ranking):
        q = (t - 0.9 - r * 0.18) / 0.25
        if q <= 0:
            continue
        c = CHARACTERS[p]
        y = 214 + r * 22
        x = int((1 - min(1, ease_out_back(q))) * W)
        d.rectangle([x + 6, y, x + W - 6, y + 19], fill=(36, 30, 64))
        d.rectangle([x + 6, y, x + 8, y + 19], fill=c["color"])
        expr = "laugh" if r == 0 else ("idle" if r < 3 else "sad")
        fc = face(c["key"], expr).crop((4, 6, 36, 38)).resize((19, 19), Image.BOX)
        img.alpha_composite(fc, (x + 10, y))
        draw_text(img, (x + 33, y + 2), ["1ST", "2ND", "3RD", "4TH"][r], GOLD if r == 0 else WHITE)
        draw_text(img, (x + 33, y + 11), c["name"], c["light"])
        draw_text(img, (x + 64, y + 7), res.stats[p], (200, 200, 230))
        draw_text(img, (x + W - 26, y + 7), f"+{pts[r]}", GOLD if r == 0 else WHITE)
    if t > 2.2:
        # Aufruf: erst selbst gegen die vier spielen (Link in Bio), dann folgen
        blink = int(t * 2) % 2 == 0
        if t < 4.6:
            draw_text(img, (W // 2, 304), "BEAT THEM ONLINE - FREE!", WHITE, center=True)
            draw_text(img, (W // 2, 313), "PLAY NOW: LINK IN BIO", GOLD if blink else WHITE, center=True)
        else:
            draw_text(img, (W // 2, 304), "WHO WINS NEXT?", WHITE, center=True)
            draw_text(img, (W // 2, 313), "FOLLOW FOR GAME " + str(game.NO % 7 + 1), GOLD if blink else WHITE,
                      center=True)
    # Konfetti
    rng = random.Random(7)
    for k in range(70):
        x = (rng.random() * W + math.sin(t * 2 + k) * 8) % W
        y = (rng.random() * H + t * (40 + rng.random() * 60)) % H
        col = CHARACTERS[k % 4]["color"] if k % 5 else GOLD
        d.rectangle([x, y, x + 1, y + (k % 2)], fill=col)
    if t < 0.15:
        img.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(255 * (1 - t / 0.15)))))
    return img


# ---------------------------------------------------------------- Musik und Effekte
SFX = {}


def mix(*sigs):
    n = max(len(x) for x in sigs)
    out = np.zeros(n)
    for x in sigs:
        out[:len(x)] += x
    return out


def sfx_library():
    if SFX:
        return SFX
    SFX.update({
        "bounce": tone(freq("A5"), 0.05, "square", 0.10, 0.5),
        "hit": tone(freq("E5"), 0.07, "square", 0.12, 0.25, slide=0.5),
        "wall": tone(freq("C5"), 0.04, "triangle", 0.15),
        "coin": np.concatenate([tone(freq("B5"), 0.04, "square", 0.09, 0.5),
                                tone(freq("E6"), 0.08, "square", 0.09, 0.5)]),
        "power": np.concatenate([tone(freq(n), 0.05, "square", 0.10, 0.25) for n in ["C5", "E5", "G5", "C6", "E6"]]),
        "boom": mix(noise(0.45, 0.30, release=0.35, seed=5), tone(70, 0.4, "triangle", 0.35, slide=-0.7)),
        "out": np.concatenate([tone(freq(n), 0.09, "square", 0.11, 0.5) for n in ["G4", "D#4", "C4"]]),
        "clear": np.concatenate([tone(freq(n), 0.04, "square", 0.10, 0.5) for n in ["C6", "E6", "G6", "C7"]]),
        "drop": tone(freq("C3"), 0.06, "triangle", 0.25, slide=-0.4),
        "jump": tone(freq("C5"), 0.10, "square", 0.08, 0.25, slide=1.0),
        "spring": tone(freq("C5"), 0.22, "square", 0.10, 0.25, slide=2.0),
        "zap": tone(freq("A6"), 0.12, "square", 0.08, 0.125, slide=-0.8),
        "fall": tone(freq("C6"), 0.5, "square", 0.08, 0.5, slide=-0.85),
        "garbage": mix(noise(0.12, 0.12, seed=8), tone(freq("F3"), 0.12, "square", 0.08, 0.5)),
        "crash": noise(0.3, 0.25, release=0.25, seed=9),
        "tick": tone(freq("E6"), 0.02, "square", 0.05, 0.5),
        "fuse": noise(0.03, 0.03, seed=11),
        "dash": mix(noise(0.12, 0.10, seed=12), tone(freq("G4"), 0.12, "square", 0.05, 0.5, slide=0.8)),
        "splash": noise(0.4, 0.22, release=0.3, seed=13),
    })
    return SFX


VOICE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets", "party", "voices")
_voices = {}


def voice(key, word, vol=0.55):
    """KI-Stimme einer Figur zu einem Sprechblasen-Wort (assets/party/voices, siehe gen_voices.py)."""
    name = "".join(c for c in word.lower() if c.isalnum())
    k = (key, name)
    if k not in _voices:
        path = os.path.join(VOICE_DIR, f"{key}_{name}.wav")
        sig = None
        if os.path.exists(path):
            from scipy.io import wavfile
            from scipy.signal import resample_poly
            sr, x = wavfile.read(path)
            x = x.astype(np.float64) / 32768.0
            if sr != SR:
                x = resample_poly(x, SR, sr)
            sig = x
        _voices[k] = sig
    sig = _voices[k]
    return None if sig is None else sig * vol


def music(track, t0, dur, style):
    """Chiptune-Loop fuer das Spiel. style: dict(bpm, bass, lead, drums)."""
    step = 60.0 / style["bpm"] / 2  # Achtel
    bass, lead = style["bass"], style["lead"]
    n = int(dur / step)
    for k in range(n):
        t = t0 + k * step
        intense = k / n > 0.7
        b = bass[k % len(bass)]
        if b:
            track.add(t, tone(freq(b), step * 0.8, "triangle", 0.20))
        ln = lead[k % len(lead)]
        if ln and (k // len(lead)) % 4 != 3 or (ln and intense):
            track.add(t, tone(freq(ln), step * 0.7, "square", 0.055, 0.25 if not intense else 0.5))
        if k % 4 == 0:
            track.add(t, tone(55, 0.09, "triangle", 0.30, slide=-0.6))
        elif k % 4 == 2:
            track.add(t, noise(0.06, 0.08, seed=k % 7))
        elif intense:
            track.add(t, noise(0.025, 0.04, seed=3))


def fanfare(track, t0):
    seq = [("C5", 0.12), ("E5", 0.12), ("G5", 0.12), ("C6", 0.36), ("A5", 0.12), ("C6", 0.5)]
    t = t0
    for n, d in seq:
        track.add(t, tone(freq(n), d * 0.95, "square", 0.12, 0.5))
        track.add(t, tone(freq(n[:-1] + str(int(n[-1]) - 2)), d * 0.95, "triangle", 0.2))
        t += d
    bass = ["C3", "G3", "A3", "F3"] * 3
    track.seq(t0 + 1.6, bass, 0.4, "triangle", 0.18, gate=0.9)
    lead = ["E5", "G5", "C6", "G5", "A5", "C6", "F5", "A5"] * 2
    track.seq(t0 + 1.6, lead, 0.2, "square", 0.05, duty=0.25)


# ---------------------------------------------------------------- Zusammenbau
def find_result(game, winner, seed0=1, tries=400, log=True):
    """Sucht einen Spielverlauf, in dem `winner` gewinnt und den das Spiel spannend findet."""
    best = None
    for s in range(seed0, seed0 + tries):
        res = game.simulate(s)
        if res.winner != winner:
            continue
        ok, why = game.exciting(res)
        if log:
            print(f"  seed {s}: Sieger ok, {res.seconds:.1f}s, spannend={ok} {why}")
        if ok:
            res.meta["seed"] = s
            return res
        if best is None:
            best = res
            best.meta["seed"] = s
    if best is None:
        raise RuntimeError("kein passender Spielverlauf gefunden")
    return best


def build_reel(game, res, out):
    """Rendert das komplette Reel (Intro, Titel, Countdown, Spiel, Ergebnis) mit Ton."""
    popups = Popups(res.events, seed=res.meta.get("seed", 0))
    # Zeitachse des Spiels: Frame-Liste mit Zeitlupe
    seq = []
    for f in range(len(res.states)):
        seq.append(f)
        if res.slow and res.slow[0] <= f < res.slow[1]:
            seq.append(f)
    hold = int(1.2 * FPS)  # Schlussbild mit FINISH
    t_intro = intro.DURATION
    t_title = t_intro + TITLE_S
    t_game = t_title + COUNT_S
    t_end = t_game + (len(seq) + hold) / FPS
    total = t_end + RESULT_S

    def frames():
        for f in range(int(intro.DURATION * FPS)):
            yield intro.frame(f / FPS)
        for f in range(int(TITLE_S * FPS)):
            yield title_frame(f / FPS, game)
        for f in range(int(COUNT_S * FPS)):
            img = game_frame(game, res, 0, popups, f / FPS)
            countdown_overlay(img, f / FPS)
            yield img
        for k, f in enumerate(seq):
            yield game_frame(game, res, f, popups, k / FPS)
        last = len(res.states) - 1
        for k in range(hold):
            img = game_frame(game, res, last, popups, (len(seq) + k) / FPS)
            finish_overlay(img, k / FPS, res.finish_text)
            yield img
        for f in range(int(RESULT_S * FPS)):
            yield result_frame(f / FPS, res, game)

    # Ton
    tr = Track(total + 1)
    intro.audio(tr, 0)
    tr.add(t_intro, tone(freq("G5"), 0.15, "square", 0.1, 0.5))
    tr.add(t_intro + 0.15, tone(freq("C6"), 0.3, "square", 0.1, 0.5))
    tr.add(t_intro, noise(0.3, 0.12, release=0.25, seed=2))
    for k in range(3):
        tr.add(t_title + k * COUNT_S / 4, tone(freq("A5"), 0.1, "square", 0.12, 0.5))
    tr.add(t_title + 3 * COUNT_S / 4, tone(freq("A6"), 0.3, "square", 0.12, 0.5))
    if getattr(game, "SONG", None):   # Synthwave-Song wie auf der Online-Plattform (songs.json)
        import synth
        song = synth.render_file(game.SONG, len(seq) / FPS)
        tr.add(t_game, song if song is not None else synth.render(game.SONG, len(seq) / FPS))
    else:
        music(tr, t_game, (len(seq)) / FPS, game.MUSIC)
    lib = sfx_library()
    # Video-Zeit je Spiel-Frame (erstes Vorkommen)
    vt = {}
    for k, f in enumerate(seq):
        vt.setdefault(f, t_game + k / FPS)
    budget = {}
    for f, _p, _r, s in res.events:
        if s and f in vt:
            key = (int(vt[f] * 20), s)  # gleiche Effekte nicht stapeln
            if key in budget:
                continue
            budget[key] = 1
            tr.add(vt[f], lib[s])
    # Stimmen der Figuren zu den Reaktionen (nicht zu dicht hintereinander)
    last_voice = -9.0
    for start, _end, p, _react, word in sorted(popups.items):
        if start not in vt or vt[start] - last_voice < 0.35:
            continue
        v = voice(CHARACTERS[p]["key"], word)
        if v is not None:
            tr.add(vt[start] + 0.05, v)
            last_voice = vt[start]
    tr.add(t_end - hold / FPS, lib["clear"])
    fanfare(tr, t_end)
    win = voice(CHARACTERS[res.winner]["key"], "WIN", vol=0.7)
    if win is not None:
        tr.add(t_end + 0.55, win)
    n = write_video(frames(), tr.render(total), out)
    return n, total


def game_frame(game, res, f, popups, t):
    img = Image.new("RGBA", (W, H), BG + (255,))
    st = res.states[f]
    game.draw(img, st, f, t)
    top_bar(img, game.NAME, game.status(st, f))
    player_strip(img, f, popups, game.alive(st), game.values(st), t)
    return img


def run_cli(game_cls):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--winner", type=int, choices=[1, 2, 3, 4], help="sonst fair ausgelost")
    ap.add_argument("--seed", type=int, default=None, help="Startwert der Suche (sonst zufaellig)")
    ap.add_argument("--still", help="nur Standbilder des Spiels (Kontaktbogen) speichern")
    args = ap.parse_args()
    game = game_cls()
    winner = (args.winner - 1) if args.winner else random.SystemRandom().randrange(4)
    seed0 = args.seed if args.seed is not None else random.SystemRandom().randrange(1, 10 ** 6)
    print(f"{game.NAME}: Sieger ausgelost -> {CHARACTERS[winner]['name']}")
    res = find_result(game, winner, seed0)
    if args.still:
        contact(game, res, args.still)
        print({"seed": res.meta["seed"], "seconds": round(res.seconds, 1)})
        return
    n, total = build_reel(game, res, args.out)
    print({"winner": CHARACTERS[res.winner]["name"], "ranking": [CHARACTERS[p]["name"] for p in res.ranking],
           "seed": res.meta["seed"], "game_s": round(res.seconds, 1), "reel_s": round(total, 1)})


def contact(game, res, path, n=8):
    popups = Popups(res.events, seed=1)
    idx = [int(k * (len(res.states) - 1) / (n - 1)) for k in range(n)]
    sheet = Image.new("RGB", (n * (W + 4), H), (255, 255, 255))
    for k, f in enumerate(idx):
        sheet.paste(game_frame(game, res, f, popups, f / FPS).convert("RGB"), (k * (W + 4), 0))
    sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(path)


__all__ = ["SimResult", "FPS", "SR", "W", "H", "CHARACTERS", "INK", "WHITE", "GOLD", "GREY",
           "FIELD_X0", "FIELD_X1", "FIELD_Y0", "FIELD_Y1", "FIELD_W", "FIELD_H", "draw_text",
           "text_width", "lighten", "darken", "run_cli", "squash"]
