"""Ton fuer die Grillbibel-Reels: erzeugtes Riff (120 BPM) mit Schlaegen passend zum Bild.
Eigene Stuecke in assets/grillbibel/musik/ haben Vorrang."""
import glob
import os
import wave

import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
RIFFS = [
    [(0, 0, .4), (.5, 0, .2), (.75, 3, .22), (1, 5, .4), (1.5, 3, .22), (1.75, 0, .22)],
    [(0, 0, .22), (.25, 0, .18), (.5, 7, .3), (.75, 5, .2), (1, 3, .4), (1.5, 5, .2), (1.75, 3, .2)],
    [(0, 0, .4), (.5, 3, .2), (.75, 5, .4), (1.25, 6, .2), (1.5, 5, .22), (1.75, 3, .22)],
    [(0, 0, .2), (.25, 0, .2), (.5, 0, .2), (.75, 10, .2), (1, 7, .4), (1.5, 5, .2), (1.75, 7, .2)],
]
GRUND = [82.41, 73.42, 87.31, 77.78]


def eigene_musik(ordner, nummer):
    dateien = sorted(f for f in glob.glob(os.path.join(ordner, "*")) if f.lower().endswith((".mp3", ".wav")))
    return dateien[nummer % len(dateien)] if dateien else None


def erzeuge(pfad, dauer, schlaege, wuschen, grill_ab, grill_bis, nummer=0, zischen=True):
    n = int(dauer * SR)
    rng = np.random.default_rng(nummer + 1)
    mix = np.zeros((n, 2))
    riff, e2 = RIFFS[nummer % 4], GRUND[(nummer // 4) % 4]

    def add(x, t, g=1.0, pan=0.0):
        i = int(t * SR)
        if i >= n:
            return
        x = x[:n - i]
        mix[i:i + len(x), 0] += x * g * (1 - max(0, pan))
        mix[i:i + len(x), 1] += x * g * (1 + min(0, pan))

    def band(x, lo, hi):
        return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), x)

    def zeit(d):
        return np.arange(int(d * SR)) / SR

    def rausch(t):
        return rng.normal(size=len(t))

    def kick():
        t = zeit(.35)
        return np.sin(2 * np.pi * (48 * t + (1 - np.exp(-t * 38)) * 3.2)) * np.exp(-t * 9)

    def clap():
        t = zeit(.22)
        return band(rausch(t), 900, 5200) * (np.exp(-t * 26) + .6 * np.exp(-((t - .012) / .004) ** 2)) * 1.3

    def hat():
        t = zeit(.06)
        return band(rausch(t), 7000, 15000) * np.exp(-t * 70)

    def bums():
        t = zeit(.6)
        return (np.sin(2 * np.pi * (38 * t + (1 - np.exp(-t * 20)) * 5)) * np.exp(-t * 6)
                + band(rausch(t), 150, 1400) * np.exp(-t * 28) * 1.2)

    def saite(fr, d):
        per = int(SR / fr)
        y = np.zeros(int(d * SR) + per)
        y[:per] = rng.uniform(-1, 1, per)
        for k in range(per, len(y), per):
            s = y[k - per:k]
            y[k:k + per] = (.5 * (s + np.roll(s, 1)) * .994)[:len(y[k:k + per])]
        y = np.tanh(y[:int(d * SR)] * 3.2)
        return band(y, 60, 3400) * np.minimum(1, (d - zeit(d)) / .03)

    def wusch(d):
        t = zeit(d)
        return band(rausch(t), 500, 5000) * (t / d) ** 2.5

    for takt in np.arange(0, dauer, 2.0):
        for versatz, ton, d in riff:
            t = takt + versatz
            fr = e2 * 2 ** (ton / 12)
            g = .55 if t < 2 or t >= grill_ab else .34
            add(saite(fr, d), t, g, -.25)
            add(saite(fr * 1.003, d), t + .008, g, .25)
            add(saite(fr / 2, d), t, g * .6)
    for k in range(int(dauer * 2)):
        add(kick(), k * .5, .9 if k % 2 == 0 else .55)
        if k % 2:
            add(clap(), k * .5, .5)
    for k in range(8, int(dauer * 4)):
        add(hat(), k * .25, .22 if k % 2 else .13, (-1) ** k * .3)
    for t, g in schlaege:
        add(bums(), t, g)
    for t, d, g in wuschen:
        add(wusch(d), t, g)
    if zischen:
        t = zeit(grill_bis - grill_ab + .8)
        knist = (rng.random(len(t)) > .9993) * rng.uniform(1, 5, len(t))
        z = band(rausch(t), 2500, 11000) * .10 + band(knist, 1500, 9000) * 1.5
        add(z * np.minimum(1, t / .15) * np.clip((t[-1] - t) / 1.6, 0, 1), grill_ab)
    mix = np.tanh(mix * .85)
    mix *= .53 / np.abs(mix).max()
    e = int(.01 * SR)
    mix[:e] *= np.linspace(0, 1, e)[:, None]
    mix[-e:] *= np.linspace(1, 0, e)[:, None]
    with wave.open(pfad, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
