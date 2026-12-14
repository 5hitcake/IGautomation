"""Schwarzes Loch baut sich auf: Sternenstaub stroemt ein, Scheibe bildet sich, Licht kruemmt sich."""
import sys

import numpy as np
from common import FPS, H, W, Writer, ease, glow, splat

DUR = 14.0
rng = np.random.default_rng(3)
N = 220000
r = np.sqrt(rng.uniform(2.0 ** 2, 5.4 ** 2, N))
th0 = rng.uniform(0, 2 * np.pi, N)
yoff = rng.normal(0, 0.012, N) * r
temp = np.clip((2.0 / r) ** 1.7, 0, 1)
col = np.stack([np.ones(N), 0.42 + 0.48 * temp, 0.10 + 0.8 * temp ** 2], 1)
# Startpunkte: weit verteilt im All
clump = rng.integers(0, 4, N)  # vier Staubwolken, die hineinspiralen
ca = clump * np.pi / 2 + 0.4
cr = rng.uniform(5.5, 7.5, N)
sx = cr * np.cos(ca) + rng.normal(0, 0.55, N)
sz = cr * np.sin(ca) + rng.normal(0, 0.55, N)
sy = rng.normal(0, 0.45, N) + (clump - 1.5) * 0.6
delay = rng.uniform(0, 1.8, N)  # nicht alle gleichzeitig
bg = rng.integers(0, W * H, 3500)
bgv = rng.random(3500) ** 7
yy, xx = np.mgrid[0:H, 0:W]
cx, cy = W / 2, H / 2

out = Writer(sys.argv[1])
for f in range(int(DUR * FPS)):
    t = f / FPS
    omega = 0.9 * (2.0 / r) ** 1.5           # Kepler: innen schneller
    th = th0 + omega * t * 1.6
    x, z = r * np.cos(th), r * np.sin(th)
    # Einstroemen: 0.4 s .. 6 s, Spirale mit zusaetzlicher Drehung
    a = np.clip((t - delay) / 3.0, 0, 1)
    a = a * a * (3 - 2 * a)
    swirl = (1 - a) * 2.4
    cs, sn = np.cos(swirl), np.sin(swirl)
    px = (1 - a) * (sx * cs - sz * sn) + a * x
    pz = (1 - a) * (sx * sn + sz * cs) + a * z
    py = (1 - a) * sy + a * yoff
    inc = np.radians(9 + 18 * (1 - ease((t - 2) / 6)))  # Kamera senkt sich auf die Scheibenebene
    Y = py * np.cos(inc) - pz * np.sin(inc)
    Z = py * np.sin(inc) + pz * np.cos(inc)
    X = px
    lens = ease((t - 4.5) / 3.0)            # Lichtkruemmung blendet ein
    Re = 1.6 * lens
    back = Z > 0
    rho = np.sqrt(X ** 2 + Y ** 2) + 1e-6
    k = np.sqrt(rho ** 2 + Re ** 2) / rho
    Xl, Yl = np.where(back, X * k, X), np.where(back, Y * k, Y)
    zoom = 175 + 70 * ease((t - 1) / 9)
    dop = (1 + 0.8 * a * np.cos(th)) ** 1.8
    b = (0.05 + 0.13 * temp) * dop * (1.0 + 1.5 * (1 - a))
    c = np.zeros((H, W, 3), np.float32)
    splat(c, cx + Xl[back] * zoom, cy - Yl[back] * zoom, col[back] * b[back, None])
    if lens > 0:
        kk = Re ** 2 / np.sqrt(rho ** 2 + Re ** 2) / rho
        sel = back & (rng.random(N) < 0.35)
        splat(c, cx - X[sel] * kk[sel] * zoom, cy + Y[sel] * kk[sel] * zoom, col[sel] * b[sel, None] * 0.35 * lens)  # noqa: E501
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / zoom
    hole = ease((t - 3.5) / 2.5)
    c[dist < 1.0] *= 1 - hole
    c += (np.exp(-((dist - 1.04) / 0.02) ** 2) * 0.8 * lens)[..., None] * np.array([1.0, 0.82, 0.55], np.float32)  # noqa: E501
    splat(c, cx + X[~back] * zoom, cy - Y[~back] * zoom, col[~back] * b[~back, None])
    img = glow(c, 2, 16, 0.9, 2.4)
    o = img.reshape(-1, 3)
    o[bg] += bgv[:, None]
    out.add(img)
out.close()
