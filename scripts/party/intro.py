# ruff: noqa: E501
"""Das feste Intro aller Party-Reels (ca. 6 s).

Ablauf:
  0.0  Logo ARCADE RIVALS faellt Buchstabe fuer Buchstabe ins Bild
  1.0  Logo wandert nach oben, die vier Spieler springen nacheinander in ihre Farbfelder
  3.4  alle jubeln, WHO WINS? knallt ins Bild
  4.0  COMMENT 1 2 3 OR 4 mit 3-2-1-Countdown, die Felder blinken reihum
  5.9  weisser Blitz -> Uebergang ins Minispiel

python scripts/party/intro.py --out intro.mp4
"""
import argparse
import math
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from audio import Track, freq, noise, tone  # noqa: E402
from figures import CHARACTERS, place, pose, shadow, sparkles, squash  # noqa: E402
from font import draw_text, text_width  # noqa: E402
from render import FPS, H, W, write_video  # noqa: E402

DURATION = 6.0
BG = (22, 18, 44)
INK = (24, 16, 34)
WHITE = (255, 255, 255)
GOLD = (255, 214, 64)
LOGO = "ARCADE RIVALS"
ENTRANCE = [1.05, 1.60, 2.15, 2.70]          # Auftritt je Spieler
SIGNATURE = ["wave", "point", "thumbsup", "idle"]  # Lumi winkt, Nyx zeigt, Sol Daumen, Rex Arme verschraenkt
CHEER = ["cheer", "fistpump", "fistpump", "laugh"]
PANEL_W, PANEL_H = 82, 100
PANELS = [(6, 44), (92, 44), (6, 184), (92, 184)]
T_WHO, T_COUNT, T_FLASH = 3.4, 4.0, 5.85


def ease_out_back(x):
    c = 1.70158
    x = min(max(x, 0.0), 1.0) - 1
    return 1 + (c + 1) * x ** 3 + c * x ** 2


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def _stars(img, t):
    d = ImageDraw.Draw(img)
    for k in range(70):
        x = (k * 53 + 17) % W
        y = (k * 97 + int(t * (6 + k % 4) * 4)) % H
        tw = (math.sin(t * 4 + k * 1.7) + 1) / 2
        v = int(70 + 130 * tw) if k % 3 else int(60 + 80 * tw)
        d.point((x, y), fill=(v, v, min(255, v + 40)))
        if k % 11 == 0 and tw > 0.7:
            for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                d.point((x + ox, y + oy), fill=(v // 2, v // 2, v))


def _background(t):
    img = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(img)
    for y in range(H):  # leichter Verlauf nach unten
        if y % 2 == 0:
            k = y / H
            d.line([(0, y), (W, y)], fill=(22 + int(18 * k), 18 + int(6 * k), 44 + int(24 * k)))
    _stars(img, t)
    return img


def _logo(img, t):
    """Logo: erst gross in der Mitte mit fallenden Buchstaben, dann klein oben."""
    move = ease((t - 0.85) / 0.3)
    big = move < 0.5
    scale = 4 if big else 2
    lines = ["ARCADE", "RIVALS"] if big else [LOGO]
    y0 = 112 if big else int(12 + (1 - move) * 50)
    k = 0
    for li, line in enumerate(lines):
        x = (W - text_width(line, scale)) // 2
        for ch in line:
            if ch != " ":
                p = (t - (0.05 + k * 0.06)) / 0.22
                if p > 0:
                    color = CHARACTERS[k % 4]["color"]
                    drop = (1 - ease_out_back(p)) * -50 if big else 0
                    wob = round(math.sin(t * 6 + k) * 1.2) if t > 1.3 else 0
                    yy = int(y0 + li * (scale * 7 + 8) + drop + wob)
                    draw_text(img, (x + scale // 2, yy + scale), ch, INK, scale)
                    draw_text(img, (x, yy), ch, color, scale)
                k += 1
            x += 6 * scale


def _panel_content(i, t):
    c = CHARACTERS[i]
    pw, ph = PANEL_W, PANEL_H
    pan = Image.new("RGBA", (pw, ph), c["dark"] + (255,))
    d = ImageDraw.Draw(pan)
    off = int(t * 10) % 14
    stripe = tuple(min(255, int(v * 1.25) + 12) for v in c["dark"])
    for s_ in range(-ph - 14, pw + 14, 14):
        xs = s_ + off
        d.line([(xs, ph), (xs + ph, 0)], fill=stripe, width=5)
    ImageDraw.Draw(pan, "RGBA").ellipse([pw // 2 - 30, ph - 34, pw // 2 + 30, ph - 14], fill=c["color"] + (90,))
    q = (t - ENTRANCE[i] - 0.25) / 0.35
    bottom = ph - 17
    if t >= T_WHO:
        sp = pose(c["key"], CHEER[i])
        hop = abs(math.sin((t - T_WHO) * 5.5 + i * 0.8))
        dy = -int(hop * 7)
        if hop < 0.15:
            sp = squash(sp, 1.06, 0.94)
    elif q > 0:
        sp = pose(c["key"], SIGNATURE[i] if q > 0.6 else "cheer")
        dy = int((1 - ease_out_back(q)) * 70) if q < 1 else 0
        if 0.55 < q < 0.75:
            sp = squash(sp, 1.1, 0.9)
        elif q >= 1:
            dy = -1 if math.sin(t * 5 + i) > 0.4 else 0
    else:
        sp = None
    if sp is not None:
        shadow(pan, pw // 2, bottom, 28)
        place(pan, sp, pw // 2, bottom + dy)
        if t >= T_WHO:
            sparkles(pan, pw // 2, 34, c["light"], t + i, radius=36, n=4)
    # Namensschild mit Nummer
    d.rectangle([0, ph - 15, pw, ph], fill=INK)
    d.rectangle([0, ph - 15, 15, ph], fill=c["color"])
    draw_text(pan, (8, ph - 11), str(c["player"]), WHITE, center=True)
    draw_text(pan, (16 + (pw - 16) // 2, ph - 11), c["name"], c["light"], center=True)
    # Rahmen; waehrend des Countdowns blinken die Felder reihum
    hl = t >= T_COUNT and int((t - T_COUNT) * 7) % 4 == i
    d.rectangle([0, 0, pw - 1, ph - 1], outline=WHITE if hl else c["color"], width=2)
    return pan


def _panel(img, i, t):
    p = (t - ENTRANCE[i]) / 0.3
    if p <= 0:
        return
    x0, y0 = PANELS[i]
    grow = min(1.0, ease_out_back(p)) if p < 1 else 1.0
    if p < 0.45:
        pan = Image.new("RGBA", (PANEL_W, PANEL_H), WHITE + (255,))
    else:
        pan = _panel_content(i, t)
    w, h = max(2, int(PANEL_W * grow)), max(2, int(PANEL_H * grow))
    if (w, h) != pan.size:
        pan = pan.resize((w, h), Image.NEAREST)
    cx, cy = x0 + PANEL_W // 2, y0 + PANEL_H // 2
    ImageDraw.Draw(img).rectangle([cx - w // 2 - 1, cy - h // 2 - 1, cx - w // 2 + w, cy - h // 2 + h], fill=INK)
    img.alpha_composite(pan, (cx - w // 2, cy - h // 2))


def _who_wins(img, t):
    p = (t - T_WHO) / 0.25
    if p <= 0:
        return
    s = 3
    text = "WHO WINS?"
    tw = text_width(text, s)
    y = 155
    d = ImageDraw.Draw(img)
    grow = ease_out_back(p)
    bh = int(14 * min(1.2, grow))
    d.rectangle([0, y + 10 - bh, W, y + 10 + bh], fill=INK)
    d.line([(0, y + 10 - bh), (W, y + 10 - bh)], fill=GOLD)
    d.line([(0, y + 10 + bh), (W, y + 10 + bh)], fill=GOLD)
    if p > 0.4:
        x = (W - tw) // 2
        shake = int(math.sin(t * 60) * 2) if p < 1.5 else 0
        for k, ch in enumerate(text):
            col = CHARACTERS[(k + int(t * 6)) % 4]["color"] if ch != "?" else GOLD
            cw = text_width(ch, s)
            draw_text(img, (x + shake, y + 2), ch, INK, s)
            draw_text(img, (x + shake, y), ch, col if ch == "?" else WHITE, s)
            x += cw + s


def _comment(img, t):
    if t < T_COUNT:
        return
    d = ImageDraw.Draw(img)
    y = 289
    d.rectangle([0, y - 3, W, H], fill=INK)
    blink = int((t - T_COUNT) * 4) % 2 == 0
    draw_text(img, (W // 2, y + 1), "COMMENT", GOLD if blink else WHITE, center=True)
    # Ziffern in Spielerfarben
    x = W // 2 - 36
    for i, c in enumerate(CHARACTERS):
        bx = x + i * 19
        d.rectangle([bx, y + 10, bx + 14, y + 24], fill=c["color"])
        d.rectangle([bx, y + 10, bx + 14, y + 24], outline=WHITE)
        draw_text(img, (bx + 8, y + 14), str(c["player"]), WHITE, center=True)
    # Countdown 3-2-1 rechts
    left = max(0.0, T_FLASH - t)
    n = min(3, int(left / 0.6) + 1)
    pulse = 1 - ((left % 0.6) / 0.6)
    s = 2 if pulse < 0.7 else 3
    draw_text(img, (W - 14, y + 9 - (s - 2) * 3), str(n), GOLD, s, center=True)
    # Zeitbalken
    frac = left / (T_FLASH - T_COUNT)
    d.rectangle([4, H - 3, 4 + int((W - 8) * frac), H - 2], fill=GOLD)


def frame(t):
    img = _background(t)
    _logo(img, t)
    for i in range(4):
        _panel(img, i, t)
    _who_wins(img, t)
    _comment(img, t)
    if t >= T_FLASH:
        a = int(255 * min(1, (t - T_FLASH) / 0.12))
        img.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, a)))
    return img


def frames(duration=DURATION, fps=FPS):
    for f in range(int(duration * fps)):
        yield frame(f / fps)


def audio(track, t0=0.0):
    """Intro-Jingle ab t0 in die Spur legen."""
    # Logo: aufsteigende Blips je Buchstabe
    scale = ["C5", "D5", "E5", "G5", "A5", "C6", "D6", "E6", "G6", "A6", "C7", "D7"]
    for k in range(12):
        track.add(t0 + 0.05 + k * 0.06, tone(freq(scale[k]), 0.06, "square", 0.10, 0.25))
    track.add(t0 + 0.8, tone(freq("C4"), 0.25, "triangle", 0.3, slide=0.0))
    track.add(t0 + 0.85, noise(0.25, 0.10, seed=3))
    # Auftritte: jede Figur hat ihren eigenen Akkord
    chords = [["E5", "G#5", "B5"], ["D#5", "F#5", "A#5"], ["G5", "B5", "D6"], ["A4", "C5", "E5"]]
    for i, te in enumerate(ENTRANCE):
        track.add(t0 + te, noise(0.15, 0.06, seed=10 + i))
        for k, n in enumerate(chords[i]):
            track.add(t0 + te + 0.25 + k * 0.045, tone(freq(n), 0.22, "square", 0.09, 0.5))
        track.add(t0 + te + 0.25, tone(freq(chords[i][0][:-1] + "3"), 0.25, "triangle", 0.25))
    # Groove ab WHO WINS?
    bass = ["C3", "C3", "G3", "C3", "A#2", "A#2", "F3", "A#2"] * 2
    lead = ["C5", None, "E5", "G5", "A#5", None, "A5", "G5", "F5", None, "A5", "C6", "D6", "C6", "A#5", "G5"]
    step = 0.15
    track.seq(t0 + T_WHO, bass, step, "triangle", 0.28, gate=0.7)
    track.seq(t0 + T_WHO, lead, step, "square", 0.08, duty=0.25)
    for k in range(int((T_FLASH - T_WHO) / step)):
        if k % 2 == 0:
            track.add(t0 + T_WHO + k * step, tone(60, 0.08, "triangle", 0.35, slide=-0.6))
        else:
            track.add(t0 + T_WHO + k * step, noise(0.05, 0.08, seed=k))
    track.add(t0 + T_WHO, noise(0.35, 0.15, release=0.2, seed=99))
    for k, n in enumerate(["G5", "G5", "G5"]):
        track.add(t0 + T_COUNT + 0.25 + k * 0.6, tone(freq(n), 0.09, "square", 0.12, 0.5))
    track.add(t0 + T_FLASH, tone(freq("C6"), 0.3, "square", 0.14, 0.5))
    track.add(t0 + T_FLASH, noise(0.3, 0.12, release=0.25, seed=7))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="intro.mp4")
    ap.add_argument("--still", help="einzelnes Bild bei --at Sekunden speichern")
    ap.add_argument("--at", type=float, default=4.5)
    args = ap.parse_args()
    if args.still:
        frame(args.at).resize((W * 3, H * 3), Image.NEAREST).save(args.still)
        return
    tr = Track(DURATION + 0.6)
    audio(tr)
    total = DURATION + 0.3
    n = write_video(frames(total), tr.render(total), args.out)
    print(f"{args.out}: {n} Frames, {total:.1f} s")


if __name__ == "__main__":
    main()
