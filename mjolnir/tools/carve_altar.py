"""Carve ᛋ ᛏ ᛞ (sowilo, tiwaz, dagaz: sun, Tyr, day) into the front panel of the hammer altar, centred on the panel.
The runes are cut as V-grooves into the painted stone: a height map from the blurred stroke mask is lit from the upper
left (so the groove's upper-left wall falls into shadow and its lower-right wall catches the light), the floor keeps the
stone's own texture, darkened, and worn gold leaf survives in patches at the bottom of the cut.
Reads assets/raw/altar.png (1024px, white ground), writes assets/raw/altar_carved.png; then
python3 tools/prepare_sprite.py altar assets/raw/altar_carved.png --height 252
usage: python3 tools/carve_altar.py"""
import json, pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNES = json.loads((ROOT / 'tools' / 'runes.json').read_text())
im = Image.open(ROOT / 'assets/raw/altar.png').convert('RGB'); W, H = im.size
a = np.array(im).astype(float)
obj = a.min(-1) < 235; ys, xs = np.nonzero(obj); bx0, bx1, by0, by1 = xs.min(), xs.max(), ys.min(), ys.max()
bw, bh = bx1 - bx0, by1 - by0
# the recessed panel, as a fraction of the altar's box (measured on the game sprite)
px0, px1, py0, py1 = bx0 + bw * 68 / 260, bx0 + bw * 190 / 260, by0 + bh * 70 / 252, by0 + bh * 168 / 252
pcx, pcy, pw, ph = (px0 + px1) / 2, (py0 + py1) / 2, px1 - px0, py1 - py0
# lay out the three runes: real stroke extents, equal gaps, the group centred on the panel
word = ['s', 't', 'd']; rh = ph * .5; gap = rh * .3
ext = []
for k in word:
    xsr = [v for seg in RUNES[k] for v in (seg[0], seg[2])]; ext.append((min(xsr), max(xsr)))
widths = [(e[1] - e[0]) * rh for e in ext]; total = sum(widths) + gap * (len(word) - 1)
x = pcx - total / 2; top = pcy - rh / 2
lw = max(4, int(rh * .105))
S = 4  # supersample the mask
mask = Image.new('L', (W * S // 4 * 4, H * S // 4 * 4), 0)
mask = Image.new('L', (W * S, H * S), 0); d = ImageDraw.Draw(mask)
rng = np.random.default_rng(7)
for k, (e0, e1), wdt in zip(word, ext, widths):
    for x0, y0, x1, y1 in RUNES[k]:
        p0 = ((x + (x0 - e0) * rh) * S, (top + y0 * rh) * S); p1 = ((x + (x1 - e0) * rh) * S, (top + y1 * rh) * S)
        # a chisel line: several slightly wandering passes so the edge is not machine-straight
        for j in range(3):
            j0 = rng.normal(0, lw * S * .05, 2); j1 = rng.normal(0, lw * S * .05, 2)
            d.line([(p0[0] + j0[0], p0[1] + j0[1]), (p1[0] + j1[0], p1[1] + j1[1])], fill=255, width=int(lw * S * (.92 + .08 * j)))
        r = lw * S * .46
        for p in (p0, p1): d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=255)
    x += wdt + gap
mask = mask.resize((W, H), Image.LANCZOS)
m = np.array(mask).astype(float) / 255
# depth: a V-groove, deepest along the centre line
dep = np.array(mask.filter(ImageFilter.GaussianBlur(lw * .35))).astype(float) / 255
gy, gx = np.gradient(-dep)
L = np.array([-.62, -.78])                                # light from the upper left
shade = -(gx * L[0] + gy * L[1]) * lw * 1.6              # a groove: its lower-right wall faces the light, its upper-left wall is in shadow
stone = a.copy()
lum = stone.mean(-1, keepdims=True)
out = stone * (1 - m[..., None] * .5)                    # the cut is in shadow
out += (np.clip(shade, -1, 1)[..., None] * 120) * m[..., None]
# worn gold leaf: only in the deepest part of the cut, broken up by the stone's own grain
core = np.clip((dep - .5) / .25, 0, 1)
grain = np.array(Image.fromarray((rng.random((H // 6 + 1, W // 6 + 1)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)).astype(float) / 255
gold = core * np.clip((grain - .18) * 1.6, 0, 1) * .8
goldc = np.array([176, 136, 70.]) * (.8 + .4 * np.clip(shade, -.5, .5)[..., None]) * (.75 + .5 * stone.mean(-1, keepdims=True) / 255)
out = out * (1 - gold[..., None] * .85) + goldc * gold[..., None] * .85
# a fine dark rim right at the edge of the cut, where the chisel bit in
rim = np.clip(m * (1 - m) * 4, 0, 1)
out *= (1 - rim[..., None] * .35)
res = np.where(obj[..., None], out, a)
Image.fromarray(res.clip(0, 255).astype(np.uint8)).save(ROOT / 'assets/raw/altar_carved.png')
print('carved, panel centre', round(pcx), round(pcy), 'rune height', round(rh))
