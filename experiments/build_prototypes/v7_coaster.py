"""Achterbahn durch den bodenlosen Tunnel: die Kamera faehrt eine geschwungene 3D-Strecke
(rauf, runter, links, rechts, 360-Grad-Rolle), flussig mit 60 Bildern pro Sekunde."""
import subprocess
import sys

import numpy as np
from common import H, W, ease, glow
from PIL import Image, ImageDraw

FPS = 60
DUR = 18.0
SEG = 24
DZ = 0.5          # Ringabstand entlang der Strecke
VIEW = 34.0       # Sichtweite entlang der Strecke
R = 2.0
F = 560
BUILD = 2.0


# ---------------------------------------------------------------- Strecke + Rahmen
def path(s):
    x = 4.5 * np.sin(s / 9.0) + 2.0 * np.sin(s / 4.3 + 1.0)
    y = 3.5 * np.sin(s / 7.5 + 0.5) + 1.6 * np.sin(s / 3.7)
    return np.stack([x, y, s], -1)


ds = 0.02
S = np.arange(0, 140, ds)
P = path(S)
T = np.gradient(P, ds, axis=0)
T /= np.linalg.norm(T, axis=1)[:, None]
N = np.zeros_like(T)
N[0] = np.cross(np.array([0, 1.0, 0]), T[0])
N[0] /= np.linalg.norm(N[0])
for i in range(1, len(S)):          # paralleler Transport: kein Ruckeln/Verdrehen
    n = N[i - 1] - np.dot(N[i - 1], T[i]) * T[i]
    N[i] = n / np.linalg.norm(n)
B = np.cross(T, N)


def frame_at(s):
    """Stufenlos zwischen den Stuetzpunkten interpoliert (kein Mikro-Ruckeln)."""
    f = min(s / ds, len(S) - 1.001)
    i = int(f)
    w = f - i

    def lerp(a):
        v = a[i] * (1 - w) + a[i + 1] * w
        return v
    t_, n_ = lerp(T), lerp(N)
    t_ /= np.linalg.norm(t_)
    n_ -= np.dot(n_, t_) * t_
    n_ /= np.linalg.norm(n_)
    return lerp(P), t_, n_, np.cross(t_, n_)


def roll_at(t):
    """Zwei weiche 360-Grad-Rollen (der 'Looping'-Moment)."""
    return 2 * np.pi * ease((t - 6.5) / 2.4) - 2 * np.pi * ease((t - 13.0) / 2.6)


def hue_rgb(h, v):
    # weiche, nicht zu grelle Farben
    return (int(255 * v * (0.62 + 0.38 * np.cos(2 * np.pi * h))),
            int(255 * v * (0.62 + 0.38 * np.cos(2 * np.pi * (h + 0.33)))),
            int(255 * v * (0.62 + 0.38 * np.cos(2 * np.pi * (h + 0.66)))))


ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",  # noqa: E501
                       "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-g", "60",  # noqa: E501
                       "-pix_fmt", "yuv420p", "-movflags", "+faststart", sys.argv[1]], stdin=subprocess.PIPE)
s_cam, v = 1.0, 0.0
ang = 2 * np.pi * np.arange(SEG) / SEG
for fi in range(int(DUR * FPS)):
    t = fi / FPS
    C, Tc, Nc, Bc = frame_at(s_cam)
    # Tempo: anfahren, bergab schneller, bergauf langsamer (wie eine Bahn)
    target = (0.0 if t < BUILD else 5.0 + 4.0 * (-Tc[1])) * ease((t - BUILD) / 1.5)
    v += (target - v) * 0.04
    s_cam += v / FPS
    rl = roll_at(t)
    camX = np.cos(rl) * Nc + np.sin(rl) * Bc
    camY = -np.sin(rl) * Nc + np.cos(rl) * Bc
    k0 = int(np.ceil((s_cam + 0.25) / DZ))
    rings = []
    for k in range(k0, k0 + int(VIEW / DZ)):
        sk = k * DZ
        Pk, Tk, Nk, Bk = frame_at(sk)
        twist = 0.18 * sk
        pts = Pk + R * (np.cos(ang + twist)[:, None] * Nk + np.sin(ang + twist)[:, None] * Bk)
        rel = pts - C
        x, y, z = rel @ camX, rel @ camY, rel @ Tc
        if np.any(z < 0.08):
            rings.append(None)
            continue
        rings.append((k, sk - s_cam, W / 2 + F * x / z, H / 2 - F * y / z))
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    build = ease(t / BUILD)
    fill = ease((t - BUILD * 0.6) / 1.4)
    for idx in range(len(rings) - 1, -1, -1):
        rg = rings[idx]
        if rg is None:
            continue
        k, dist, xs, ys = rg
        fog = np.clip(2.2 / max(dist, 0.3) ** 0.8, 0, 0.82) * np.clip((VIEW - dist) / 9, 0, 1)
        if fog < 0.02 or idx / len(rings) > build:
            continue
        h = k * 0.012 + 0.03 * t
        nxt = rings[idx + 1] if idx + 1 < len(rings) else None
        if nxt is not None and fill > 0:
            _, _, xs2, ys2 = nxt
            fcol = hue_rgb(h + 0.2, fog * 0.5 * fill)
            for i in range(SEG):
                if (i + k) % 2:
                    continue
                j = (i + 1) % SEG
                d.polygon([(xs[i], ys[i]), (xs[j], ys[j]), (xs2[j], ys2[j]), (xs2[i], ys2[i])], fill=fcol)
        gate = k % 12 == 0   # helle "Tore" alle paar Meter: Tempogefuehl
        lw = max(1, int((7 if gate else 4) / max(dist, 0.5)))
        col = hue_rgb(h + (0.5 if gate else 0), min(1, fog * (1.3 if gate else 0.85)))
        d.line(list(zip(xs, ys)) + [(xs[0], ys[0])], fill=col, width=lw)
        if nxt is not None:
            _, _, xs2, ys2 = nxt
            lc = hue_rgb(h + 0.5, fog * 0.6)
            for i in range(0, SEG, 2):
                d.line((xs[i], ys[i], xs2[i], ys2[i]), fill=lc, width=max(1, int(3 / max(dist, 0.5))))
    a = np.asarray(img, np.float32) / 255
    out = glow(a, 2, 16, 0.7, 1.0)
    ff.stdin.write((np.clip(out, 0, 1) * 255).astype(np.uint8).tobytes())
ff.stdin.close()
ff.wait()
