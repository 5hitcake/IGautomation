"""Bodenloses Loch: ein Tunnel nur aus geraden Linien wird Linie fuer Linie gebaut,
dann faellt die Kamera hinein - endlos, kein Boden in Sicht."""
import sys

import numpy as np
from common import FPS, H, W, Writer, ease, glow
from PIL import Image, ImageDraw

DUR = 16.0
SEG = 24          # Ecken pro Ring (gerade Kanten)
RINGS = 70
DZ = 0.45         # Abstand der Ringe in der Tiefe
F = 520           # Brennweite
R = 2.2           # Tunnelradius
BUILD_END = 4.5
cx0, cy0 = W / 2, H / 2


def hue_rgb(h, v):
    return (int(255 * v * (0.55 + 0.45 * np.cos(2 * np.pi * h))),
            int(255 * v * (0.55 + 0.45 * np.cos(2 * np.pi * (h + 0.33)))),
            int(255 * v * (0.55 + 0.45 * np.cos(2 * np.pi * (h + 0.66)))))


out = Writer(sys.argv[1])
fall_z = 0.0
for fi in range(int(DUR * FPS)):
    t = fi / FPS
    speed = 2.6 * ease((t - BUILD_END) / 2.5) + 1.2 * ease((t - 10) / 3)   # Fall beschleunigt
    fall_z += speed / FPS
    twist_amt = 0.06 + 0.10 * ease((t - 6) / 4)                          # Strudel wird staerker
    spin = 0.25 * t
    # Fluchtpunkt schwankt leicht -> Tiefe wirkt staerker
    cx = cx0 + 60 * np.sin(0.7 * t) * ease((t - 4) / 3)
    cy = cy0 + 45 * np.sin(0.5 * t + 1) * ease((t - 4) / 3)
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    off = fall_z % DZ
    first = int(fall_z // DZ)
    pts = []
    for k in range(RINGS):
        z = 0.35 + k * DZ - off
        depth_id = first + k
        ang0 = spin + depth_id * DZ * twist_amt * 6
        a = ang0 + 2 * np.pi * np.arange(SEG) / SEG
        sc = F / z
        pts.append((z, depth_id, cx + R * np.cos(a) * sc, cy + R * np.sin(a) * sc))
    # Aufbau: erst die Laengslinien von aussen nach innen, dann die Ringe
    build_long = ease(t / (BUILD_END * 0.55))
    build_ring = ease((t - BUILD_END * 0.35) / (BUILD_END * 0.65))
    for k in range(RINGS - 1, -1, -1):          # hinten zuerst
        z, did, xs, ys = pts[k]
        fog = np.clip(3.2 / (z ** 0.85), 0, 1) * np.clip((RINGS * DZ - z) / 8, 0, 1)
        h = did * 0.035 + 0.05 * t
        # Schachbrett-Felder (klassischer Op-Art-Sog), blenden nach dem Aufbau ein
        fill = ease((t - BUILD_END) / 2.0)
        if fill > 0 and k + 1 < RINGS and fog > 0.02:
            _, _, xs2, ys2 = pts[k + 1]
            fcol = hue_rgb(h + 0.25, fog * 0.55 * fill)
            for i in range(SEG):
                if (i + did) % 2:
                    continue
                j = (i + 1) % SEG
                d.polygon([(xs[i], ys[i]), (xs[j], ys[j]), (xs2[j], ys2[j]), (xs2[i], ys2[i])], fill=fcol)
        # Ring: gerade Kanten, entsteht ab Laengsfortschritt bis zu dieser Tiefe
        ring_vis = build_ring * (RINGS - k) / RINGS * 1.0
        if ring_vis > 0 and fog > 0.02:
            n_edges = int(SEG * min(1, ring_vis * 2.2))
            col = hue_rgb(h, fog * 0.9)
            for i in range(n_edges):
                j = (i + 1) % SEG
                d.line((xs[i], ys[i], xs[j], ys[j]), fill=col, width=max(1, int(6 / z)))
        # Laengslinien zum naechsten Ring (gerade Stuecke, ergeben die Spirale)
        if k + 1 < RINGS and build_long * RINGS > k and fog > 0.02:
            _, _, xs2, ys2 = pts[k + 1]
            col = hue_rgb(h + 0.5, fog * 0.75)
            step = 1 if t > BUILD_END else max(1, int(4 * (1 - build_long)) + 1)
            for i in range(0, SEG, step):
                d.line((xs[i], ys[i], xs2[i], ys2[i]), fill=col, width=max(1, int(4 / z)))
    a = np.asarray(img, np.float32) / 255
    out.add(glow(a, 2, 16, 1.0, 1.8))
out.close()
