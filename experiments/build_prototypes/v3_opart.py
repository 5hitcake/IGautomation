"""Linien-Illusion: gerade Linien werden gezogen, das Gehirn sieht einen gekruemmten 3D-Koerper."""
import sys

import numpy as np
from common import FPS, H, W, Writer, ease
from PIL import Image, ImageDraw, ImageFont

DUR = 15.0
SS = 2  # Supersampling gegen Treppen
n = 120
font = ImageFont.truetype("assets/fonts/Poppins-SemiBold.ttf", 54 * SS)


def project(p, yaw, pitch):
    x = p[..., 0] * np.cos(yaw) + p[..., 2] * np.sin(yaw)
    z = -p[..., 0] * np.sin(yaw) + p[..., 2] * np.cos(yaw)
    y = p[..., 1] * np.cos(pitch) - z * np.sin(pitch)
    z2 = p[..., 1] * np.sin(pitch) + z * np.cos(pitch)
    f = 900 * SS
    return W * SS / 2 + f * x / (z2 + 4.2), H * SS / 2 - f * y / (z2 + 4.2), z2


out = Writer(sys.argv[1])
for fi in range(int(DUR * FPS)):
    t = fi / FPS
    twist = 2.3 * np.cos(np.pi * ease((t - 8.5) / 4.0))     # Verdrehung: Sanduhr -> Zylinder -> Sanduhr
    yaw = 0.5 * t + 0.9 * ease((t - 5) / 4)
    pitch = np.radians(12 + 22 * np.sin(0.35 * t))
    img = Image.new("RGB", (W * SS, H * SS), (244, 241, 233))
    d = ImageDraw.Draw(img)
    a = 2 * np.pi * np.arange(n) / n
    segs = []
    for sgn, colr in ((1, (22, 22, 32)), (-1, (205, 38, 52))):
        p1 = np.stack([1.15 * np.cos(a), np.full(n, -1.55), 1.15 * np.sin(a)], 1)
        p2 = np.stack([1.15 * np.cos(a + sgn * twist), np.full(n, 1.55), 1.15 * np.sin(a + sgn * twist)], 1)
        x1, y1, z1 = project(p1, yaw, pitch)
        x2, y2, z2 = project(p2, yaw, pitch)
        for i in range(n):
            k = i + (0 if sgn == 1 else n)
            start = 0.3 + k * (4.8 / (2 * n))        # Linie fuer Linie in ~5 s
            g = ease((t - start) / 0.35)
            if g <= 0:
                continue
            ex, ey = x1[i] + (x2[i] - x1[i]) * g, y1[i] + (y2[i] - y1[i]) * g
            segs.append(((z1[i] + z2[i]) / 2, (x1[i], y1[i], ex, ey), colr))
    for _, xy, colr in sorted(segs, key=lambda s: -s[0]):
        d.line(xy, fill=colr, width=2 * SS)
    if t > 10.5:
        a_txt = ease((t - 10.5) / 0.8)
        c = tuple(int(244 + (v - 244) * a_txt) for v in (22, 22, 32))
        d.text((W * SS / 2, 300 * SS), "Only straight lines.", font=font, fill=c, anchor="mm")
    out.add(img.resize((W, H), Image.LANCZOS))
out.close()
