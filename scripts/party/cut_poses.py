# ruff: noqa: E501
"""Zerlegt generierte Posen-Sheets (weisser Hintergrund) in einzelne Pixel-Sprites.

python scripts/party/cut_poses.py <key> <sheet> <namen,komma,getrennt> [indizes] [--height N]
Figuren werden zeilenweise von links nach rechts gezaehlt; mit indizes (z.B. 0,1,2,3,5,7)
waehlt man aus mehr Figuren aus. Ausgabe: assets/party/poses/<key>_<name>.png
"""
import argparse
import os
from collections import deque

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "assets", "party", "poses")


def background(arr, tol=60):
    white = np.abs(arr.astype(int) - 255).sum(2) < tol
    h, w = white.shape
    bg = np.zeros((h, w), bool)
    q = deque([(y, x) for y in range(h) for x in (0, w - 1)] + [(y, x) for x in range(w) for y in (0, h - 1)])
    while q:
        y, x = q.popleft()
        if 0 <= y < h and 0 <= x < w and white[y, x] and not bg[y, x]:
            bg[y, x] = True
            q.extend(((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)))
    return bg


def figures(sheet):
    arr = np.array(sheet.convert("RGB"))
    bg = background(arr)
    fg = ndimage.binary_closing(~bg, iterations=3)
    lab, n = ndimage.label(fg, structure=np.ones((3, 3)))
    boxes = ndimage.find_objects(lab)
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    keep = [(b, i + 1) for i, b in enumerate(boxes) if sizes[i] > 0.15 * sizes.max()]
    hmax = max(b[0].stop - b[0].start for b, _ in keep)
    keep = [(b, i) for b, i in keep if b[0].stop - b[0].start > 0.4 * hmax]
    rowh = hmax * 0.6
    keep.sort(key=lambda t: (round(t[0][0].stop / rowh), t[0][1].start))
    out = []
    for (ys, xs), i in keep:
        rgb = arr[ys, xs]
        mask = (lab[ys, xs] == i) & ~bg[ys, xs]
        out.append((rgb, mask))
    return out, hmax


def to_sprite(rgb, mask, factor):
    img = Image.fromarray(np.dstack([rgb, np.where(mask, 255, 0)]).astype(np.uint8), "RGBA")
    nw, nh = max(1, round(img.width / factor)), max(1, round(img.height / factor))
    small = img.convert("RGB").resize((nw, nh), Image.BOX).quantize(colors=28, method=Image.MEDIANCUT).convert("RGB")
    a = np.array(img.getchannel("A").resize((nw, nh), Image.BOX)) > 130
    sprite = Image.fromarray(np.dstack([np.array(small), np.where(a, 255, 0)]).astype(np.uint8), "RGBA")
    return sprite.crop(sprite.getbbox())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("key")
    ap.add_argument("sheet")
    ap.add_argument("names")
    ap.add_argument("indices", nargs="?")
    ap.add_argument("--height", type=int, default=78, help="Zielhoehe der hoechsten stehenden Figur")
    args = ap.parse_args()
    figs, hmax = figures(Image.open(args.sheet))
    names = args.names.split(",")
    idx = [int(i) for i in args.indices.split(",")] if args.indices else list(range(len(names)))
    factor = hmax / args.height
    os.makedirs(OUT, exist_ok=True)
    print(f"{args.key}: {len(figs)} Figuren gefunden")
    for name, i in zip(names, idx):
        rgb, mask = figs[i]
        s = to_sprite(rgb, mask, factor)
        s.save(os.path.join(OUT, f"{args.key}_{name}.png"))
        print(" ", name, s.size)


if __name__ == "__main__":
    main()
