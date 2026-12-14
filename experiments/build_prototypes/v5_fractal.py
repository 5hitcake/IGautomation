"""Fraktal-Wachstum: ein leuchtender Baum waechst nach Regeln, dann taucht die Kamera hinein."""
import sys

import numpy as np
from common import FPS, H, W, Writer, ease, glow
from PIL import Image, ImageDraw

DUR = 15.0
DEPTH = 12
rng = np.random.default_rng(11)
branches = []  # (x0, y0, x1, y1, depth)


def grow(x, y, ang, length, depth):
    if depth > DEPTH:
        return
    x1, y1 = x + np.cos(ang) * length, y + np.sin(ang) * length
    branches.append((x, y, x1, y1, depth))
    spread = 0.42 + 0.12 * rng.standard_normal()
    for sgn in (-1, 1):
        grow(x1, y1, ang + sgn * spread + 0.05 * rng.standard_normal(), length * (0.74 + 0.04 * rng.random()),
             depth + 1)


grow(0.0, 0.0, -np.pi / 2, 1.0, 0)
B = np.array(branches)
# Zielpunkt fuer den Zoom: eine Astspitze rechts oben
tips = B[B[:, 4] == DEPTH]
target = tips[np.argmin((tips[:, 2] - 1.2) ** 2 + (tips[:, 3] + 2.6) ** 2)][2:4]
GROW_END = 8.0
out = Writer(sys.argv[1])
for fi in range(int(DUR * FPS)):
    t = fi / FPS
    level = (t / GROW_END) * (DEPTH + 1)
    z = ease((t - 8.5) / 6.0)
    scale = 270 * (1 + 7 * z ** 1.6)
    cx = 0 * (1 - z) + target[0] * z
    cy = -2.2 * (1 - z) + target[1] * z
    rot = 0.25 * z
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    for x0, y0, x1, y1, dep in B:
        g = np.clip(level - dep, 0, 1)
        if g <= 0:
            continue
        ex, ey = x0 + (x1 - x0) * g, y0 + (y1 - y0) * g
        pts = []
        for px, py in ((x0, y0), (ex, ey)):
            dx, dy = px - cx, py - cy
            rx, ry = dx * np.cos(rot) - dy * np.sin(rot), dx * np.sin(rot) + dy * np.cos(rot)
            pts.append((W / 2 + rx * scale, H / 2 + ry * scale))
        h = dep / DEPTH
        colr = (int(255 * (0.3 + 0.7 * h)), int(255 * (0.15 + 0.5 * (1 - h))), int(255 * (0.9 - 0.4 * h)))
        wdt = max(1, int((DEPTH + 1 - dep) * 0.9 * (scale / 270) ** 0.6))
        d.line(pts, fill=colr, width=wdt)
    a = np.asarray(img, np.float32) / 255
    out.add(glow(a * 0.7, 2, 14, 0.8, 1.6))
out.close()
