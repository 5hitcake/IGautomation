"""Draw the valknut, Odin's knot, as a gold emblem: assets/valknut.webp (used on the title screen and the panel corners).

Three equilateral triangles of equal size, each pushed out towards one of its own corners (up, lower left, lower
right), drawn as wide bands. They interlace like Borromean rings: every band passes over the next one and under the
one before it. Each band has a dark ink rim and a polished-gold bevel (light along the outer edge, deeper inside).
Rendered 4x larger and scaled down for clean edges.
Usage: python3 mjolnir/tools/make_valknut.py
"""
import math
import pathlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ASSETS = pathlib.Path(__file__).resolve().parent.parent / 'assets'
SS, OUT = 2048, 512            # render size, output size
OFF, BAND = .26, .17           # how far each triangle is pushed towards its corner, band width (both x circumradius)
R, C, EDGE = SS * .36, (SS / 2, SS * .57), SS * .011


def tri(cx, cy, r):
    return [(cx + r * math.cos(math.radians(-90 + 120 * k)), cy + r * math.sin(math.radians(-90 + 120 * k))) for k in range(3)]


def mask(poly):
    m = Image.new('L', (SS, SS), 0); ImageDraw.Draw(m).polygon(poly, fill=255)
    return np.asarray(m).astype(float) / 255


layers = []
for k in range(3):
    a = math.radians(-90 + 120 * k)
    cx, cy = C[0] + OFF * R * math.cos(a), C[1] + OFF * R * math.sin(a)
    ro, ri = R, R - BAND * R * 2
    band = np.clip(mask(tri(cx, cy, ro)) - mask(tri(cx, cy, ri)), 0, 1)
    core = np.clip(mask(tri(cx, cy, ro - EDGE)) - mask(tri(cx, cy, ri + EDGE)), 0, 1)
    # where across the band a pixel lies (0 at the outer edge, 1 inside), from a blurred outer mask
    t = np.asarray(Image.fromarray((mask(tri(cx, cy, ro)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(BAND * R * .5))).astype(float) / 255
    gold = np.stack([.97 - .36 * t, .79 - .36 * t, .40 - .25 * t], -1) + np.clip(1 - np.abs(t - .35) * 4, 0, 1)[..., None] * .22
    rgb = np.clip(gold, 0, 1) * core[..., None] + np.array([.10, .06, .04]) * (1 - core[..., None])
    layers.append((band > .5, rgb))
# Borromean weave: band i lies over band i+1 and under band i-1
own = np.full((SS, SS), -1)
for i in range(3):
    own[layers[i][0] & ~layers[(i + 2) % 3][0] & (own < 0)] = i
for i in range(3):
    own[(own < 0) & layers[i][0]] = i
img, alpha = np.zeros((SS, SS, 3)), np.zeros((SS, SS))
for i in range(3):
    m = own == i; img[m] = layers[i][1][m]; alpha[m] = 1
im = Image.fromarray(np.dstack([img * 255, alpha * 255]).astype(np.uint8))
im = im.crop(im.getbbox())
im = im.resize((OUT, round(OUT * im.height / im.width)), Image.LANCZOS)
im.save(ASSETS / 'valknut.webp', 'WEBP', quality=92, method=6)
print('valknut:', im.size)
