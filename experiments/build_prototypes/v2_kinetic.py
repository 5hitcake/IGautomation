"""Kinetische Skulptur: Metallkugeln an Faeden fallen ein und formen nacheinander 3D-Figuren."""
import sys

import numpy as np
from common import FPS, H, W, Writer, ease
from PIL import Image, ImageDraw, ImageFilter

DUR = 15.0
n = 20
g = np.linspace(-1, 1, n)
GX, GZ = np.meshgrid(g, g)
GX, GZ = GX.ravel(), GZ.ravel()
R = np.sqrt(GX ** 2 + GZ ** 2)
ANG = np.arctan2(GZ, GX)
drop_at = 0.3 + R / R.max() * 2.2  # von innen nach aussen


def shape(i, t):
    if i == 0:
        return 0.42 * np.sin(4.5 * R - 3.2 * t) * np.exp(-0.3 * R ** 2)            # Welle
    if i == 1:
        return 0.75 * np.sqrt(np.clip(1 - (R / 1.15) ** 2, 0, 1)) - 0.25            # Kuppel
    if i == 2:
        return 0.45 * np.sin(3 * ANG + 5 * R - 2.0 * t)                            # Spirale
    return 0.5 * (GX ** 2 - GZ ** 2) * np.cos(0.8 * t) + 0.1 * np.sin(6 * R - 3 * t)  # Sattel


SCHED = [(3.0, 0), (6.0, 1), (9.0, 2), (12.0, 3)]


def height(t):
    if t < SCHED[0][0]:
        return shape(0, t) * ease((t - 2.4) / 0.6)
    for k in range(len(SCHED) - 1):
        t0, s0 = SCHED[k]
        t1, s1 = SCHED[k + 1]
        if t < t1:
            m = ease((t - (t1 - 0.9)) / 0.9)
            return shape(s0, t) * (1 - m) + shape(s1, t) * m
    return shape(SCHED[-1][1], t)


# Kugel-Sprite (Metall mit Glanzlicht), einmal vorberechnet
S = 64
yy, xx = np.mgrid[0:S, 0:S]
d = np.sqrt((xx - S / 2) ** 2 + (yy - S / 2) ** 2) / (S / 2)
nz = np.sqrt(np.clip(1 - d ** 2, 0, 1))
nx, ny = (xx - S / 2) / (S / 2), (yy - S / 2) / (S / 2)
L = np.array([-0.5, -0.6, 0.62])
diff = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
spec = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1) ** 40
base = np.stack([0.75 * diff + 0.12, 0.66 * diff + 0.10, 0.48 * diff + 0.08], -1) + spec[..., None] * 1.1
rim = np.clip((d - 0.75) / 0.25, 0, 1) * (ny > 0) * 0.25
base += rim[..., None] * np.array([0.3, 0.5, 0.9])
alpha = np.clip((1 - d) * S / 2, 0, 1)
SPRITE = Image.fromarray(np.dstack([np.clip(base, 0, 1) * 255, alpha * 255]).astype(np.uint8), "RGBA")

bgimg = Image.new("RGB", (W, H), (8, 8, 12))
bd = ImageDraw.Draw(bgimg)
for y in range(H):  # Spot von oben
    v = int(8 + 22 * np.exp(-((y - 300) / 900) ** 2))
    bd.line((0, y, W, y), fill=(v, v, v + 4))
spot = Image.new("L", (W, H), 0)
ImageDraw.Draw(spot).ellipse((W / 2 - 600, H / 2 - 450, W / 2 + 600, H / 2 + 650), fill=70)
bgimg.paste((40, 40, 52), (0, 0), spot.filter(ImageFilter.GaussianBlur(160)))

out = Writer(sys.argv[1])
f_len, zc = 980, 3.3
for fi in range(int(DUR * FPS)):
    t = fi / FPS
    h = height(t)
    # Einfallen von oben mit kleinem Nachfedern
    ft = np.clip(t - drop_at, 0, None)
    fall = np.where(ft < 0.5, 2.6 * (1 - (ft / 0.5) ** 2), 0.06 * np.exp(-6 * (ft - 0.5)) * np.cos(14 * (ft - 0.5)))  # noqa: E501
    Y = np.where(t < drop_at, 9.0, h + fall)
    yaw = np.radians(25 + 14 * t)
    pitch = np.radians(20)
    x = GX * np.cos(yaw) + GZ * np.sin(yaw)
    z = -GX * np.sin(yaw) + GZ * np.cos(yaw)
    y2 = Y * np.cos(pitch) - z * np.sin(pitch)
    z2 = Y * np.sin(pitch) + z * np.cos(pitch)
    sx = W / 2 + f_len * x / (z2 + zc)
    sy = H / 2 + 120 - f_len * y2 / (z2 + zc)
    top_y = H / 2 + 120 - f_len * (1.9 * np.cos(pitch) - z * np.sin(pitch)) / (z2 + zc)
    rad = 21 * zc / (z2 + zc)
    img = bgimg.copy()
    dr = ImageDraw.Draw(img)
    for i in np.argsort(-z2):
        dr.line((sx[i], min(top_y[i], 0), sx[i], sy[i]), fill=(70, 70, 82), width=1)
    for i in np.argsort(-z2):
        s = max(4, int(rad[i] * 2))
        img.paste(SPRITE.resize((s, s), Image.BILINEAR), (int(sx[i] - s / 2), int(sy[i] - s / 2)),
                  SPRITE.resize((s, s), Image.BILINEAR))
    out.add(img)
out.close()
