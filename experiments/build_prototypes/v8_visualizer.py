"""Visualizer-Fahrt: Achterbahn durch einen Tunnel mit wechselnden Formen, im iTunes-Visualizer-Stil
(Video-Feedback-Spuren, weiche Farbflaechen) und Beat-Wellen (hier simuliert, spaeter aus der Musik).

  python v8_visualizer.py out.mp4 [Sekunden]"""
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
FPS = 60
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
BPM = 120.0
SEG = 36
DZ = 0.5
VIEW = 30.0
R = 2.0
F = 560
BUILD = 2.0
SHAPE_LEN = 70.0   # Streckenlaenge je Form
SHAPES = ["circle", 3, 4, "star", 6, "circle", 4, "star5", 3, 6]
PATTERNS = ["checker", "lines", "stripes", "checker", "lines", "stripes"]
rng = np.random.default_rng(5)


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- Strecke + Rahmen
HALL_C, HALL_GAP, HALL_HALF = 80.0, 160.0, 30.0   # weite Raeume: Zentrum, Abstand, halbe Laenge
DROP_D, DROP_L = 40.0, 22.0                       # Fallmoment: Hoehe und Laenge des Absturzes


def smooth_np(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def path(s):
    s = np.asarray(s, float)
    drop = sum(DROP_D * smooth_np((s - (c - 28)) / DROP_L) for c in np.arange(HALL_C, 60 + DUR * 12, HALL_GAP))  # noqa: E501
    x = 4.5 * np.sin(s / 9.0) + 2.0 * np.sin(s / 4.3 + 1.0) + 1.2 * np.sin(s / 17.0)
    y = 3.5 * np.sin(s / 7.5 + 0.5) + 1.6 * np.sin(s / 3.7) + 1.0 * np.sin(s / 21.0 + 2) - drop
    return np.stack([x, y, s], -1)


ds = 0.02
S = np.arange(0, 60 + DUR * 12, ds)
P = path(S)
T = np.gradient(P, ds, axis=0)
T /= np.linalg.norm(T, axis=1)[:, None]
N = np.zeros_like(T)
N[0] = np.cross(np.array([0, 1.0, 0]), T[0])
N[0] /= np.linalg.norm(N[0])
for i in range(1, len(S)):
    n = N[i - 1] - np.dot(N[i - 1], T[i]) * T[i]
    N[i] = n / np.linalg.norm(n)


def frame_at(s):
    f = min(s / ds, len(S) - 1.001)
    i = int(f)
    w = f - i
    p = P[i] * (1 - w) + P[i + 1] * w
    t_ = T[i] * (1 - w) + T[i + 1] * w
    t_ /= np.linalg.norm(t_)
    n_ = N[i] * (1 - w) + N[i + 1] * w
    n_ -= np.dot(n_, t_) * t_
    n_ /= np.linalg.norm(n_)
    return p, t_, n_, np.cross(t_, n_)


# ---------------------------------------------------------------- Formen
ANG = 2 * np.pi * np.arange(SEG) / SEG


def radius_of(shape, a):
    if shape == "circle":
        return np.ones_like(a)
    if shape in ("star", "star5"):
        k = 5 if shape == "star5" else 6
        return 0.72 + 0.28 * np.cos(k * a) ** 2
    n = shape
    seg = 2 * np.pi / n
    return np.cos(np.pi / n) / np.cos((a % seg) - seg / 2)


def ring_radius(sk):
    idx = sk / SHAPE_LEN
    i = int(idx)
    m = ease((idx - i - 0.8) / 0.2)    # die letzten 20 % jedes Abschnitts: weich zur naechsten Form
    r0 = radius_of(SHAPES[i % len(SHAPES)], ANG)
    r1 = radius_of(SHAPES[(i + 1) % len(SHAPES)], ANG)
    return r0 * (1 - m) + r1 * m, PATTERNS[i % len(PATTERNS)]


def hall(s):
    """0 = Tunnel, 1 = unendlicher Raum (Waende weg, Sterne, Lichtringe als Weg)."""
    h = 0.0
    for c in np.arange(HALL_C, S[-1] + HALL_GAP, HALL_GAP):
        h = max(h, ease((s - (c - HALL_HALF)) / 10) * ease(((c + HALL_HALF) - s) / 10))
    return h


def poly_runs(d, xs, ys, fill, width):
    """Geschlossener Ring, aber nur die Stuecke, deren Punkte vor der Kamera liegen."""
    n = len(xs)
    ok = ~np.isnan(xs)
    if ok.all():
        d.line(list(zip(xs, ys)) + [(xs[0], ys[0])], fill=fill, width=width)
        return
    for i in range(n):
        j = (i + 1) % n
        if ok[i] and ok[j]:
            d.line((xs[i], ys[i], xs[j], ys[j]), fill=fill, width=width)


def beat(t):
    ph = (t * BPM / 60.0) % 1.0
    return np.exp(-ph * 7.0)


def hue_rgb(h, v, sat=0.42):
    return (int(255 * v * (1 - sat + sat * np.cos(2 * np.pi * h))),
            int(255 * v * (1 - sat + sat * np.cos(2 * np.pi * (h + 0.33)))),
            int(255 * v * (1 - sat + sat * np.cos(2 * np.pi * (h + 0.66)))))


def roll_at(t):
    """Rollen in regelmaessigen Abstaenden (Looping-Momente), immer weich."""
    total = 0.0
    for start in np.arange(7.0, DUR, 13.0):
        total += 2 * np.pi * ease((t - start) / 2.6) * (1 if int(start) % 2 else -1)
    return total


# Hintergrund-Farbflaechen (iTunes-Look): sanfte grosse Verlaeufe, einmal vorberechnet
yy, xx = np.mgrid[0:H // 4, 0:W // 4].astype(np.float32)


def background(t):
    h = 0.02 * t
    c1 = np.array(hue_rgb(h, 1.0, 0.5), np.float32) / 255
    c2 = np.array(hue_rgb(h + 0.35, 1.0, 0.5), np.float32) / 255
    g = (np.sin(xx / 70 + t * 0.3) + np.cos(yy / 90 - t * 0.2)) * 0.25 + 0.5
    bg = (c1 * g[..., None] + c2 * (1 - g[..., None])) * 0.16
    return np.asarray(Image.fromarray((bg * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32) / 255  # noqa: E501


ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",  # noqa: E501
                       "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-g", "60",  # noqa: E501
                       "-pix_fmt", "yuv420p", "-movflags", "+faststart", sys.argv[1]], stdin=subprocess.PIPE)
s_cam, v = 1.0, 0.0
prev = np.zeros((H, W, 3), np.float32)
sparks = []  # Lichtpunkte entlang der Wand: (s, Winkel, Farbe)
for k in range(400):
    sparks.append((rng.uniform(2, S[-1] - 50), rng.uniform(0, 2 * np.pi), rng.random()))
sparks = np.array(sparks)
# Sterne im Raum rund um die Strecke
NST = 5000
st_s = rng.uniform(0, S[-1], NST)
st_a = rng.uniform(0, 2 * np.pi, NST)
st_d = rng.uniform(10, 60, NST)
st_i = np.clip((st_s / ds).astype(int), 0, len(S) - 1)
STARS = P[st_i] + st_d[:, None] * (np.cos(st_a)[:, None] * N[st_i] + np.sin(st_a)[:, None] * np.cross(T[st_i], N[st_i]))  # noqa: E501
STARS[:, 2] += rng.uniform(-5, 5, NST)
st_c = rng.random(NST)
# Leuchtkugeln, die der Kamera entgegenfliegen
NORB = 25   # Feedback 12/2026: weniger Leuchtkugeln (vorher 70)
orb_s = rng.uniform(5, 5 + VIEW, NORB)
orb_a = rng.uniform(0, 2 * np.pi, NORB)
orb_r = rng.uniform(0.15, 0.85, NORB) ** 0.7
orb_h = rng.random(NORB)
orb_v = rng.uniform(3, 9, NORB)
PREVIEW = [float(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else None

for fi in range(int(DUR * FPS)):
    t = fi / FPS
    b = beat(t)
    C, Tc, Nc, Bc = frame_at(s_cam)
    target = (0.0 if t < BUILD else 5.5 + 3.5 * (-Tc[1])) * ease((t - BUILD) / 1.5)
    v += (target - v) * 0.04
    s_cam += v / FPS
    orb_s -= orb_v / FPS
    gone = orb_s < s_cam + 0.3
    orb_s[gone] = s_cam + rng.uniform(VIEW * 0.5, VIEW * 0.9, gone.sum())
    orb_a[gone] = rng.uniform(0, 2 * np.pi, gone.sum())
    if PREVIEW is not None and not any(abs(t - p_) < 0.5 / FPS for p_ in PREVIEW):
        continue
    hc = hall(s_cam)
    fall = float(np.clip(-Tc[1] * 1.3 - 0.3, 0, 1))
    if PREVIEW is not None:
        print(f"t={t:.1f} s={s_cam:.1f} hall={hc:.2f} fall={fall:.2f}", flush=True)
    Fe = F * (1 - 0.3 * fall)                      # beim Fallen weiterer Blickwinkel
    rl = roll_at(t)
    camX = np.cos(rl) * Nc + np.sin(rl) * Bc
    camY = -np.sin(rl) * Nc + np.cos(rl) * Bc
    k0 = int(np.ceil((s_cam + 0.25) / DZ))
    rings = []
    for k in range(k0, k0 + int(VIEW / DZ)):
        sk = k * DZ
        Pk, Tk, Nk, Bk = frame_at(sk)
        rr, pat = ring_radius(sk)
        hk = hall(sk)
        # Beat-Welle: laeuft von der Kamera in den Tunnel hinein
        wave = 1 + 0.10 * b * np.exp(-((sk - s_cam - 6 * ((t * BPM / 60) % 1) * 3) / 3.0) ** 2) + 0.03 * b
        twist = 0.15 * sk
        rad = R * rr * wave * (1 + 7 * hk)
        pts = Pk + rad[:, None] * (np.cos(ANG + twist)[:, None] * Nk + np.sin(ANG + twist)[:, None] * Bk)
        rel = pts - C
        z = rel @ Tc
        gate = None
        if k % 8 == 0 and hk > 0.05:               # im offenen Raum: schwebende Lichtringe zeigen den Weg
            gp = Pk + R * 1.15 * wave * (np.cos(ANG)[:, None] * Nk + np.sin(ANG)[:, None] * Bk)
            gr = gp - C
            gz = gr @ Tc
            if np.all(gz > 0.15):
                gate = (W / 2 + Fe * (gr @ camX) / gz, H / 2 - Fe * (gr @ camY) / gz, gz)
        if np.all(z < 0.08):
            rings.append(None if gate is None else (k, sk - s_cam, None, None, pat, hk, gate))
            continue
        zc = np.where(z < 0.08, np.nan, z)          # Punkte hinter der Kamera: Segment wird ausgelassen
        rings.append((k, sk - s_cam, W / 2 + Fe * (rel @ camX) / zc, H / 2 - Fe * (rel @ camY) / zc, pat, hk, gate))  # noqa: E501
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    # Sterne (im Tunnel schwach durch die Luecken, im offenen Raum voll)
    rel = STARS - C
    z = rel @ Tc
    m = (z > 1) & (z < 90)
    sx = W / 2 + Fe * (rel[m] @ camX) / z[m]
    sy = H / 2 - Fe * (rel[m] @ camY) / z[m]
    sb = (0.12 + 0.88 * hc) * np.clip((90 - z[m]) / 30, 0, 1)
    warp = (0.02 + 0.10 * fall) * v / 6           # Lichtstreifen: beim Fallen ziehen die Sterne lang
    for x, y, zz, bb, cc in zip(sx, sy, z[m], sb, st_c[m]):
        if -20 < x < W + 20 and -20 < y < H + 20:
            r = max(1.0, 70 / zz)
            col = hue_rgb(cc, min(1, bb * (0.9 + 0.4 * b)), 0.3)
            if warp > 0.03:
                d.line((x, y, x + (x - W / 2) * warp, y + (y - H / 2) * warp), fill=col, width=max(1, int(r)))
            d.ellipse((x - r, y - r, x + r, y + r), fill=col)
    build = ease(t / BUILD)
    fill = ease((t - BUILD * 0.6) / 1.4)
    for idx in range(len(rings) - 1, -1, -1):
        rg = rings[idx]
        if rg is None or idx / len(rings) > build:
            continue
        k, dist, xs, ys, pat, hk, gate = rg
        if gate is not None:
            gx, gy, gz = gate
            ga = hk * np.clip(3.0 / max(dist, 0.5), 0, 1) * np.clip((VIEW - dist) / 8, 0, 1)
            gc = hue_rgb(k * 0.013 + 0.03 * t + 0.5, min(1, ga * (1.3 + 0.7 * b)), 0.55)
            for i in range(0, SEG, 2):
                r = max(2.0, 32 / gz[i]) * (1 + 0.5 * b)
                d.ellipse((gx[i] - r, gy[i] - r, gx[i] + r, gy[i] + r), fill=gc)
        if xs is None:
            continue
        wall = 1 - 0.55 * hk                      # in der Halle bleiben die Waende als riesiges Gitter
        fog = np.clip(2.0 / max(dist, 0.3) ** 0.8, 0, 0.8) * np.clip((VIEW - dist) / 8, 0, 1)
        if fog < 0.02:
            continue
        h = k * 0.010 + 0.025 * t
        nxt = rings[idx + 1] if idx + 1 < len(rings) else None
        if nxt is not None and fill > 0 and pat != "lines":
            xs2, ys2 = nxt[2], nxt[3]
            fcol = hue_rgb(h + 0.2, fog * (0.45 + 0.25 * b) * fill * wall * (1 - hk))
            for i in range(SEG):
                on = (i + k) % 2 == 0 if pat == "checker" else (i // 3) % 2 == 0
                if not on:
                    continue
                j = (i + 1) % SEG
                if np.isnan(xs[i] + xs[j] + xs2[i] + xs2[j]):
                    continue
                d.polygon([(xs[i], ys[i]), (xs[j], ys[j]), (xs2[j], ys2[j]), (xs2[i], ys2[i])], fill=fcol)
        gate = k % 10 == 0
        lw = max(1, int((8 if gate else 4) / max(dist, 0.5)))
        col = hue_rgb(h + (0.5 if gate else 0), min(1, wall * fog * ((1.2 + 0.8 * b) if gate else 0.9)))
        poly_runs(d, xs, ys, col, lw)
        if nxt is not None:
            xs2, ys2 = nxt[2], nxt[3]
            lc = hue_rgb(h + 0.5, fog * 0.6 * wall)
            step = 2 if pat != "lines" else 1
            for i in range(0, SEG, step):
                if np.isnan(xs[i] + xs2[i]):
                    continue
                d.line((xs[i], ys[i], xs2[i], ys2[i]), fill=lc, width=max(1, int(3 / max(dist, 0.5))))
    # Lichtpunkte an der Wand
    near = sparks[(sparks[:, 0] > s_cam + 0.5) & (sparks[:, 0] < s_cam + VIEW * 0.7)]
    for s_, a_, hs in near:
        if hall(s_) > 0.3:
            continue
        Pk, Tk, Nk, Bk = frame_at(s_)
        p = Pk + 0.92 * R * (np.cos(a_) * Nk + np.sin(a_) * Bk)
        rel = p - C
        z = rel @ Tc
        if z < 0.2:
            continue
        x, y = W / 2 + Fe * (rel @ camX) / z, H / 2 - Fe * (rel @ camY) / z
        r = max(1.5, 14 / z)
        d.ellipse((x - r, y - r, x + r, y + r), fill=hue_rgb(hs, 1.0, 0.6))
    # Leuchtkugeln: kommen entgegen, ziehen nah an der Kamera einen Lichtschweif
    order = np.argsort(-orb_s)
    for i in order:
        pts2 = []
        for back in (0.0, 0.05 * (v + orb_v[i])):
            Pk, Tk, Nk, Bk = frame_at(orb_s[i] + back)
            hk = hall(orb_s[i])
            rr = orb_r[i] * R * 0.8 * (1 + 2.5 * hk)
            p = Pk + rr * (np.cos(orb_a[i]) * Nk + np.sin(orb_a[i]) * Bk)
            rel = p - C
            z = rel @ Tc
            if z < 0.15:
                break
            pts2.append((W / 2 + Fe * (rel @ camX) / z, H / 2 - Fe * (rel @ camY) / z, z))
        if len(pts2) < 2:
            continue
        (x, y, z), (x2, y2, _) = pts2
        dist = orb_s[i] - s_cam
        a = np.clip((VIEW * 0.9 - dist) / 6, 0, 1)
        r = max(2.0, 34 / z) * (1 + 0.35 * b)
        if r > 70:
            continue
        hcol = orb_h[i] + 0.02 * t
        for j in range(10, 0, -1):                 # Lichtschweif: wird nach hinten duenner und dunkler
            q = j / 10
            tx, ty, tr = x + (x2 - x) * q, y + (y2 - y) * q, r * 0.55 * (1 - q * 0.8)
            d.ellipse((tx - tr, ty - tr, tx + tr, ty + tr), fill=hue_rgb(hcol, a * 0.55 * (1 - q), 0.55))
        d.ellipse((x - r * 2.2, y - r * 2.2, x + r * 2.2, y + r * 2.2), fill=hue_rgb(hcol, a * 0.35, 0.6))
        d.ellipse((x - r, y - r, x + r, y + r), fill=hue_rgb(hcol, a * 0.95, 0.35))
        rc = r * 0.45
        d.ellipse((x - rc, y - rc, x + rc, y + rc), fill=hue_rgb(hcol, a, 0.05))
    cur = np.asarray(img, np.float32) / 255
    # Video-Feedback (iTunes-Spuren): altes Bild leicht vergroessert + gedreht, verblasst, Farbe wandert
    pim = Image.fromarray((np.clip(prev, 0, 1) * 255).astype(np.uint8))
    pim = pim.rotate(0.35 * np.sin(0.2 * t), resample=Image.BILINEAR, center=(W / 2, H / 2))
    z = 1.018
    pim = pim.resize((int(W * z), int(H * z)), Image.BILINEAR).crop(
        ((int(W * z) - W) // 2, (int(H * z) - H) // 2, (int(W * z) - W) // 2 + W, (int(H * z) - H) // 2 + H))
    fb = np.asarray(pim, np.float32) / 255
    fb = fb[..., [1, 2, 0]] * 0.05 + fb * 0.72          # leichte Farbwanderung in den Spuren
    frame = np.maximum(cur, fb) + background(t) * (1 + 0.6 * hc)   # in der Halle: farbige Nebel
    small = Image.fromarray((np.clip(frame, 0, 1) * 255).astype(np.uint8)).resize((W // 2, H // 2), Image.BILINEAR)  # noqa: E501
    g = np.asarray(small.filter(ImageFilter.GaussianBlur(7)).resize((W, H), Image.BILINEAR), np.float32) / 255
    out = frame + g * (0.6 + 0.4 * b)
    if PREVIEW is not None:
        Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save(f"{sys.argv[1]}_{t:05.1f}.png")
    prev = np.maximum(cur, fb) if PREVIEW is None else prev
    ff.stdin.write((np.clip(out, 0, 1) * 255).astype(np.uint8).tobytes())
ff.stdin.close()
ff.wait()
