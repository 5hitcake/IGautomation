"""Prozedural erzeugte Cinemagraph-Loops (keine Video-KI noetig, keine echten
Aufnahmen): subtile, nahtlos loopende Bewegung ueber einem sonst statischen Foto.

  steam_frame(photo, t, duration)  - aufsteigende Dampfschwaden (passt zu fast
                                      jedem Rezept)
  ember_frame(photo, t, duration)  - flackernde Glut/Glanzlichter in warmen
                                      (rot/orange) Bildbereichen (passt zu
                                      Kohle-/Feuer-Aufnahmen)

Beide Funktionen sind rein periodisch in t (Periode = duration), damit das
Video nahtlos loopt: frame(0) == frame(duration).
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter


def _loop_env(phase):
    """0 -> 0 -> 1 -> 0 ueber einen vollen Zyklus (glatt, keine Sprungstelle)."""
    return math.sin(math.pi * phase) ** 1.5


class SteamLoop:
    def __init__(self, size, duration, n_particles=10, band=(0.42, 0.92), seed=7):
        self.w, self.h = size
        self.duration = duration
        rng = np.random.default_rng(seed)
        self.particles = []
        for i in range(n_particles):
            self.particles.append({
                "x": rng.uniform(0.28, 0.72) * self.w,
                "phase": rng.uniform(0, 1),
                "wiggle": rng.uniform(14, 34),
                "wiggle_freq": rng.integers(1, 3),
                "radius": rng.uniform(34, 62),
                "rise": rng.uniform(0.30, 0.46) * self.h,
                "alpha": rng.uniform(0.10, 0.20),
            })
        self.y0 = band[0] * self.h
        self.y1 = band[1] * self.h

    def frame(self, t):
        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        for p in self.particles:
            phase = (t / self.duration + p["phase"]) % 1.0
            env = _loop_env(phase)
            if env <= 0.01:
                continue
            y = self.y1 - phase * p["rise"]
            x = p["x"] + p["wiggle"] * math.sin(2 * math.pi * p["wiggle_freq"] * phase)
            r = p["radius"] * (0.7 + 0.3 * phase)
            a = int(255 * p["alpha"] * env)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 252, 245, a))
        layer = layer.filter(ImageFilter.GaussianBlur(22))
        return layer


def steam_frame(photo, t, duration, loop=None):
    loop = loop or SteamLoop(photo.size, duration)
    base = photo.convert("RGBA")
    base.alpha_composite(loop.frame(t))
    return base.convert("RGB")


def _hot_mask(photo):
    """Weiche Maske ueber warmen (rot/orange) Bildbereichen - z.B. Glut, Flamme,
    glasierte Oberflaechen - fuer den Glut-Flacker-Effekt."""
    arr = np.asarray(photo.convert("RGB"), dtype=np.float32)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    warmth = np.clip((r - b) / 255.0, 0, 1) * np.clip((r - g * 0.5) / 255.0, 0, 1)
    bright = np.clip(r / 255.0, 0, 1)
    mask = np.clip(warmth * bright * 1.8, 0, 1)
    mask_img = Image.fromarray((mask * 255).astype("uint8"), "L")
    return mask_img.filter(ImageFilter.GaussianBlur(18))


class EmberLoop:
    def __init__(self, duration, seed=11):
        self.duration = duration
        rng = np.random.default_rng(seed)
        self.harmonics = [(k, rng.uniform(0, 2 * math.pi), rng.uniform(0.3, 1.0) / k)
                          for k in (1, 2, 3, 5)]

    def brightness(self, t):
        phase = t / self.duration
        val = sum(amp * math.sin(2 * math.pi * k * phase + ph) for k, ph, amp in self.harmonics)
        norm = sum(amp for _, _, amp in self.harmonics)
        return val / norm  # -1..1


def ember_frame(photo, t, duration, mask=None, loop=None, strength=0.35):
    loop = loop or EmberLoop(duration)
    mask = mask if mask is not None else _hot_mask(photo)
    b = 1.0 + strength * loop.brightness(t)
    brightened = ImageEnhance.Brightness(photo.convert("RGB")).enhance(max(0.3, b))
    return Image.composite(brightened, photo.convert("RGB"), mask)


def pick_effect(methods_available):
    """Glut-Flackern wenn Kohle/Feuer beteiligt ist, sonst Dampf (passt immer)."""
    return "ember" if "kohle" in (methods_available or []) else "steam"
