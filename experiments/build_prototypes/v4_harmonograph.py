"""Harmonograph: gedaempfte Pendel zeichnen Schleife fuer Schleife ein leuchtendes 3D-Band."""
import sys

import numpy as np
from common import FPS, H, W, Writer, ease, glow, splat

DUR = 14.0
DRAW = 12.5
T = np.linspace(0, 260, 200000)


def pend(f, p, dmp):
    return np.sin(f * T + p) * np.exp(-dmp * T)


xh = pend(2.01, 0, 0.0035) + pend(3.0, 1.2, 0.005)
yh = pend(3.003, 0.5, 0.0038) + pend(2.0, 2.0, 0.0045)
zh = pend(1.0, 0.3, 0.003)  # dritte Achse: leichte Tiefe
hue = np.linspace(0, 1.6, len(T))
COL = np.stack([0.6 + 0.4 * np.cos(2 * np.pi * hue), 0.5 + 0.5 * np.cos(2 * np.pi * (hue + 0.33)),
                0.6 + 0.4 * np.cos(2 * np.pi * (hue + 0.66))], 1).astype(np.float32) * 0.16

canvas = np.zeros((H, W, 3), np.float32)
out = Writer(sys.argv[1])
done = 0
for fi in range(int(DUR * FPS)):
    t = fi / FPS
    upto = int(len(T) * (ease(t / DRAW) * 0.85 + 0.15 * min(1, t / DRAW)))
    upto = min(len(T), max(upto, done))
    yaw = 0.25 * np.sin(0.3 * t)
    s = 250
    if upto > done:
        sl = slice(done, upto)
        x = xh[sl] * np.cos(yaw) + zh[sl] * np.sin(yaw)
        splat(canvas, W / 2 + x * s, H / 2 + yh[sl] * s, COL[sl])
        done = upto
    img = glow(canvas, 1, 6, 0.7, 1.0) + np.array([0.015, 0.015, 0.03], np.float32)
    if done < len(T):  # leuchtende Stiftspitze
        px, py = int(W / 2 + xh[done - 1] * s), int(H / 2 + yh[done - 1] * s)
        yy, xx = np.ogrid[max(0, py - 30):py + 30, max(0, px - 30):px + 30]
        dd = np.exp(-((xx - px) ** 2 + (yy - py) ** 2) / 60.0)
        img[max(0, py - 30):py + 30, max(0, px - 30):px + 30] += dd[..., None] * np.array([1, 1, 1], np.float32)  # noqa: E501
    out.add(img)
out.close()
