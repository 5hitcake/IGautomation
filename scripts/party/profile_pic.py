"""Profilbild fuer Instagram (1080x1080, kreisfest): die vier Spieler-Koepfe in ihren Farben.

python scripts/party/profile_pic.py --out profil.png [--variant faces|logo]
"""
import argparse
import math
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figures import CHARACTERS  # noqa: E402
from font import draw_text, text_width  # noqa: E402
from partykit import face, stars  # noqa: E402

S = 216  # x5 = 1080


def faces_variant():
    img = Image.new("RGBA", (S, S), (22, 18, 44, 255))
    d = ImageDraw.Draw(img)
    c = S // 2
    # vier Farbsegmente (Tortenstuecke) mit Strahlen
    quads = [(-1, -1), (1, -1), (-1, 1), (1, 1)]
    for i, (qx, qy) in enumerate(quads):
        col = CHARACTERS[i]["color"]
        dark = tuple(int(v * 0.45) for v in col)
        x0, y0 = (0 if qx < 0 else c), (0 if qy < 0 else c)
        d.rectangle([x0, y0, x0 + c, y0 + c], fill=dark)
        for k in range(0, 8):
            a0 = math.atan2(qy, qx) - 0.6 + k * 0.17
            pts = [(c, c), (c + math.cos(a0) * 200, c + math.sin(a0) * 200),
                   (c + math.cos(a0 + 0.07) * 200, c + math.sin(a0 + 0.07) * 200)]
            d.polygon(pts, fill=tuple(int(v * 0.6) for v in col))
    d.line([(c, 0), (c, S)], fill=(22, 18, 44), width=3)
    d.line([(0, c), (S, c)], fill=(22, 18, 44), width=3)
    exprs = ["laugh", "point", "fistpump", "idle"]
    for i in (2, 3, 0, 1):  # untere Reihe zuerst, obere Koepfe liegen darueber
        qx, qy = quads[i]
        f = face(CHARACTERS[i]["key"], exprs[i]).crop((0, 0, 40, 36))
        f2 = f.resize((80, 72), Image.NEAREST)
        cx, cy = c + qx * 38, c + qy * 34 + (6 if qy > 0 else 0)
        img.alpha_composite(f2, (int(cx - 40), int(cy - 36)))
    # Kreis-Rand (Instagram schneidet rund)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, S - 1, S - 1], fill=255)
    ring = ImageDraw.Draw(img)
    ring.ellipse([2, 2, S - 3, S - 3], outline=(255, 214, 64), width=3)
    return img


def logo_variant():
    img = Image.new("RGBA", (S, S), (22, 18, 44, 255))
    stars(img, 1.0, n=60)
    for i, c in enumerate(CHARACTERS):
        f = face(c["key"], ["laugh", "point", "fistpump", "idle"][i])
        img.alpha_composite(f, (int(S / 2 - 88 + i * 44), 52))
    for li, line in enumerate(["ARCADE", "RIVALS"]):
        x = (S - text_width(line, 4)) // 2
        for k, ch in enumerate(line):
            col = CHARACTERS[(k + li * 2) % 4]["color"]
            draw_text(img, (x + 2, 104 + li * 38 + 4), ch, (10, 6, 20), 4)
            draw_text(img, (x, 104 + li * 38), ch, col, 4)
            x += 24
    ImageDraw.Draw(img).ellipse([2, 2, S - 3, S - 3], outline=(255, 214, 64), width=3)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--variant", choices=["faces", "logo"], default="faces")
    args = ap.parse_args()
    img = faces_variant() if args.variant == "faces" else logo_variant()
    img.convert("RGB").resize((S * 5, S * 5), Image.NEAREST).save(args.out)
    print(args.out)


if __name__ == "__main__":
    main()
