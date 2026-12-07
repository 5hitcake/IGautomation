"""Draw the valknut, Odin's knot, as a gold emblem: assets/valknut.webp (used on the title screen and the panel corners).

Three equilateral triangles of equal size, each pushed out towards one of its own corners (up, lower left, lower
right), drawn as wide bands. They interlace like Borromean rings: every band passes over the next one and under the
one before it. Each band has a dark ink rim and a polished-gold bevel (light along the outer edge, deeper inside).
Rendered 4x larger and scaled down for clean edges.
If assets/raw/valknut.png exists (a black-on-white valknut drawn elsewhere), that exact shape is used and coloured in gold.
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


RAW = ASSETS / 'raw' / 'valknut.png'
if RAW.exists():
    # the shape given by hand (assets/raw/valknut.png, black on white), coloured in the game's gold: polished gold
    # bands, light at the top and deeper towards the bottom, with a thin dark ink rim along every edge
    src = Image.open(RAW).convert('L')
    sh = (np.asarray(src).astype(float) < 128)
    m = Image.fromarray((sh * 255).astype(np.uint8)).resize((SS, SS), Image.LANCZOS)
    a = np.asarray(m).astype(float) / 255
    core = np.asarray(m.filter(ImageFilter.MinFilter(9))).astype(float) / 255
    yy, xx = np.mgrid[:SS, :SS] / SS
    t = np.clip(yy * .9 + xx * .15, 0, 1)
    rim = np.asarray(m.filter(ImageFilter.MinFilter(31)).filter(ImageFilter.GaussianBlur(10))).astype(float) / 255
    gold = np.stack([.98 - .34 * t, .80 - .36 * t, .40 - .26 * t], -1) * (.82 + .18 * rim[..., None]) + (1 - rim[..., None]) * .1
    rgb = np.clip(gold, 0, 1) * core[..., None] + np.array([.10, .06, .04]) * (1 - core[..., None])
    im = Image.fromarray(np.dstack([rgb * 255, a * 255]).astype(np.uint8))
else:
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
# square canvas centred on the smallest circle around the knot, so it sits truly centred in the rune ring
al = np.asarray(im.getchannel('A')) > 100
ys, xs = np.where(al)
pts = np.stack([xs, ys], 1).astype(float)
pts = pts[(xs == xs.min()) | (xs == xs.max()) | (ys == ys.min()) | (ys == ys.max()) | np.isin(np.arange(len(xs)), np.argsort(-(xs + ys))[:200]) | np.isin(np.arange(len(xs)), np.argsort(-(ys - xs))[:200])]
def circle(P):
    # minimal enclosing circle by brute force over pairs and triples of a few extreme points
    from itertools import combinations
    best = None
    def ok(c, r): return np.all(np.hypot(P[:, 0] - c[0], P[:, 1] - c[1]) <= r + .5)
    ext = P[np.unique(np.concatenate([np.argsort(P[:, 0])[:3], np.argsort(-P[:, 0])[:3], np.argsort(P[:, 1])[:3], np.argsort(-P[:, 1])[:3]]))]
    for a_, b_ in combinations(ext, 2):
        c = (a_ + b_) / 2; r = np.hypot(*(a_ - b_)) / 2
        if (best is None or r < best[1]) and ok(c, r): best = (c, r)
    for a_, b_, c_ in combinations(ext, 3):
        d = 2 * (a_[0] * (b_[1] - c_[1]) + b_[0] * (c_[1] - a_[1]) + c_[0] * (a_[1] - b_[1]))
        if abs(d) < 1e-9: continue
        ux = ((a_ @ a_) * (b_[1] - c_[1]) + (b_ @ b_) * (c_[1] - a_[1]) + (c_ @ c_) * (a_[1] - b_[1])) / d
        uy = ((a_ @ a_) * (c_[0] - b_[0]) + (b_ @ b_) * (a_[0] - c_[0]) + (c_ @ c_) * (b_[0] - a_[0])) / d
        r = np.hypot(a_[0] - ux, a_[1] - uy)
        if (best is None or r < best[1]) and ok((ux, uy), r): best = ((ux, uy), r)
    return best
(ccx, ccy), cr = circle(pts)
side = int(np.ceil(cr * 2)) + 4
sq = Image.new('RGBA', (side, side), (0, 0, 0, 0)); sq.alpha_composite(im, (round(side / 2 - ccx), round(side / 2 - ccy)))
im = sq.resize((OUT, OUT), Image.LANCZOS)
im.save(ASSETS / 'valknut.webp', 'WEBP', quality=92, method=6)
print('valknut:', im.size, 'enclosing circle centre', round(ccx), round(ccy), 'r', round(cr))



# ---- the seal: the valknut inside a ring of the 24 runes of the elder futhark (the title emblem) ----
# writes assets/valknut_ring.webp (the rune ring alone) and assets/valknut_seal.webp (ring and valknut together)
import json
RUNES = json.loads((pathlib.Path(__file__).resolve().parent / 'runes.json').read_text())
FUTHARK = ['f', 'u', 'th', 'a', 'r', 'k', 'g', 'w', 'h', 'n', 'i', 'j', 'ei', 'p', 'z', 's', 't', 'b', 'e', 'm', 'l', 'ng', 'd', 'o']
S2 = 2048
seal = Image.new('RGBA', (S2, S2), (0, 0, 0, 0))
cx = cy = S2 / 2
ro, rr, ri = S2 * .49, S2 * .35, S2 * .335      # outer rim, rune band inner edge, inner rim
VK_FILL = .86                                    # the valknut's enclosing circle, as a share of the inner rim
yy, xx = np.mgrid[:S2, :S2]; dist = np.hypot(xx - cx, yy - cy)
ringband = ((dist <= ro) & (dist >= ri)).astype(float)
ang = np.arctan2(yy - cy, xx - cx)
# polished gold ring: brighter towards the top left, with a soft bevel at both edges
tband = np.clip((dist - ri) / (ro - ri), 0, 1)
light = .55 + .45 * np.clip(-np.sin(ang + .6), -1, 1) * .5
gold = np.stack([.96 * light + .1, .77 * light + .05, .38 * light], -1) * (1 - .25 * np.abs(tband - .5) * 2)[..., None]
edge = (np.abs(dist - ro) < S2 * .008) | (np.abs(dist - ri) < S2 * .008) | (np.abs(dist - rr) < S2 * .005) | (np.abs(dist - (ro - S2 * .022)) < S2 * .003)
rgb = np.clip(gold, 0, 1); rgb[edge] = [.10, .06, .04]
arr = np.dstack([rgb * 255, ringband * 255]).astype(np.uint8)
seal = Image.fromarray(arr)
# the runes, carved into the band as dark grooves, upright and reading clockwise from the top
dr = ImageDraw.Draw(seal)
rmid, rh = (ro - S2 * .022 + rr) / 2, (ro - S2 * .022 - rr) * .74
lw = round(S2 * .016)
for n, key in enumerate(FUTHARK):
    a = -math.pi / 2 + n * 2 * math.pi / len(FUTHARK)
    ux, uy = math.cos(a), math.sin(a)          # outward
    tx, ty = -uy, ux                            # clockwise tangent
    for x0, y0, x1, y1 in RUNES[key]:
        pts = []
        for px, py in ((x0, y0), (x1, y1)):
            # rune space: x across (0..~.6), y down (0 top .. 1 bottom); the rune's top points outwards
            u = (px - .3) * rh; v = (.5 - py) * rh
            pts.append((cx + ux * (rmid + v) + tx * u, cy + uy * (rmid + v) + ty * u))
        dr.line(pts, fill=(24, 14, 8, 255), width=lw)
        for p in pts: dr.ellipse([p[0] - lw / 2, p[1] - lw / 2, p[0] + lw / 2, p[1] + lw / 2], fill=(24, 14, 8, 255))
# the ring alone (the title spins it slowly around the still valknut), then the whole seal
seal.resize((512, 512), Image.LANCZOS).save(ASSETS / 'valknut_ring.webp', 'WEBP', quality=92, method=6)
# the valknut in the middle
vk = Image.open(ASSETS / 'valknut.webp').convert('RGBA')
w = round(ri * 2 * VK_FILL)   # the knot's enclosing circle fills VK_FILL of the ring's inner circle, same centre
seal.alpha_composite(vk.resize((w, w), Image.LANCZOS), (round(cx - w / 2), round(cy - w / 2)))
seal = seal.resize((512, 512), Image.LANCZOS)
seal.save(ASSETS / 'valknut_seal.webp', 'WEBP', quality=92, method=6)
print('valknut seal: 512x512')
