# ruff: noqa: E501
"""Retro-Synthwave-Songs fuer die Reels, klanggleich mit der Online-Plattform.

Die Songs stehen in platform/public/js/songs.json und werden dort im Browser per WebAudio
gespielt (platform/public/js/sound.js). Diese Datei rendert dieselben Songs mit numpy/scipy:
gleiche Oszillatoren, Filter, Drums und Lautstaerken.
"""
import json
import math
import os

import numpy as np
from audio import SR
from scipy.signal import butter, lfilter

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SONGS_PATH = os.path.join(ROOT, "platform", "public", "js", "songs.json")
NOTE = {"C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3, "G": -2, "G#": -1, "A": 0, "A#": 1, "B": 2}
MUSIC_BUS = 0.45

_data = None


def songs():
    global _data
    if _data is None:
        with open(SONGS_PATH, encoding="utf-8") as fh:
            _data = json.load(fh)
    return _data


def hz(note):
    name, octave = note[:-1], int(note[-1])
    return 440.0 * 2 ** ((NOTE[name] + (octave - 4) * 12) / 12)


def _osc(kind, f, n):
    ph = (f * np.arange(n) / SR) % 1.0
    if kind == "square":
        return np.where(ph < 0.5, 1.0, -1.0)
    if kind == "sawtooth":
        return 2 * ph - 1
    if kind == "triangle":
        return 4 * np.abs(ph - 0.5) - 1
    return np.sin(2 * np.pi * ph)


def _lowpass(x, cutoff, q=6.0):
    """Resonanter Tiefpass (RBJ-Biquad, wie WebAudio BiquadFilter 'lowpass')."""
    w0 = 2 * math.pi * cutoff / SR
    alpha = math.sin(w0) / (2 * q)
    cw = math.cos(w0)
    b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
    a = [1 + alpha, -2 * cw, 1 - alpha]
    return lfilter(np.array(b) / a[0], np.array(a) / a[0], x)


def voice(buf, t, f, dur, kind="square", vol=0.1, cutoff=0, attack=0.005, release=0.05):
    n = int((dur + 0.02) * SR)
    x = _osc(kind, f, n)
    if cutoff:
        x = _lowpass(x, cutoff)
    e = np.ones(n)
    na = max(1, int(attack * SR))
    e[:na] = np.linspace(0.0001, 1, na)
    hold = int(max(attack, dur - release) * SR)
    end = int(dur * SR)
    if end > hold:
        e[hold:end] = np.exp(np.linspace(0, math.log(0.0001), end - hold))
    e[end:] = 0
    _add(buf, t, x * e * vol)


_noise = np.random.default_rng(7).uniform(-1, 1, SR)
_hp_cache = {}


def noise(buf, t, dur, vol=0.1, hp=6000):
    if hp not in _hp_cache:
        b, a = butter(2, hp / (SR / 2), "highpass")
        _hp_cache[hp] = lfilter(b, a, _noise)
    n = int(dur * SR)
    x = _hp_cache[hp][:n]
    _add(buf, t, x * vol * np.exp(np.linspace(0, math.log(0.0001), n)))


def kick(buf, t, vol=0.5):
    n = int(0.25 * SR)
    tt = np.arange(n) / SR
    f = np.maximum(42, 150 * (42 / 150) ** (np.minimum(tt, 0.12) / 0.12))
    ph = np.cumsum(f) / SR
    e = np.exp(np.linspace(0, math.log(0.0001), int(0.22 * SR)))
    e = np.concatenate([e, np.zeros(n - len(e))])
    _add(buf, t, np.sin(2 * np.pi * ph) * e * vol)


def _add(buf, t, sig):
    i = int(t * SR)
    j = min(len(buf), i + len(sig))
    if j > i:
        buf[i:j] += sig[: j - i]


def render_file(name, seconds, fade=1.2):
    """KI-Song aus platform/public/music/<name>.mp3 (falls vorhanden), auf `seconds` gekuerzt/geloopt."""
    path = os.path.join(ROOT, "platform", "public", "music", f"{name}.mp3")
    if not os.path.exists(path):
        return None
    import subprocess
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    n = int(seconds * SR)
    if len(x) < n:
        x = np.tile(x, n // max(1, len(x)) + 1)
    out = x[:n] * 0.5
    nf = min(len(out), int(fade * SR))
    if nf:
        out[-nf:] *= np.linspace(1, 0, nf)
    return out


def render(name, seconds, fade=1.2):
    """Song `name` als Mono-Signal (float, Lautstaerke wie im Browser) fuer `seconds` Sekunden."""
    data = songs()
    song, chords = data["songs"][name], data["chords"]
    step_dur = 60 / song["bpm"] / 4
    leads = [ln.split() for ln in song["lead"]] if song.get("lead") else None
    buf = np.zeros(int((seconds + 1) * SR))
    k, t = 0, 0.0
    while t < seconds:
        i, bar = k % 16, (k // 16) % len(song["bars"])
        chord = chords[song["bars"][bar]]
        root = chord[0]
        d = song["drums"]
        if d["kick"][i] == "x":
            kick(buf, t, 0.45)
        if d["snare"][i] == "x":
            noise(buf, t, 0.16, 0.16, 1800)
            voice(buf, t, 190, 0.08, "triangle", 0.12)
        if d["hat"][i] == "x":
            noise(buf, t, 0.04, 0.05, 8000)
        bs = song["bass"]
        if bs["pattern"][i] == "x":
            octave = 2 if bs.get("octJump") and i % 4 == 2 else 1
            voice(buf, t, hz(root + "2") * octave, step_dur * 0.9, bs["type"], bs["vol"], bs.get("cutoff", 0))
        a = song["arp"]
        notes = [n + str(a["oct"]) for n in chord] + [chord[0] + str(a["oct"] + 1)]
        voice(buf, t, hz(notes[a["pattern"][i] % len(notes)]), a["len"], a["type"], a["vol"])
        if leads:
            tok = leads[bar][i]
            if tok != ".":
                ln = 1
                while i + ln < 16 and leads[bar][i + ln] == ".":
                    ln += 1
                dur = min(ln, 4) * step_dur * 0.95
                voice(buf, t, hz(tok), dur, "square", 0.055, release=0.08)
                voice(buf, t + 0.012, hz(tok) * 1.004, dur, "sawtooth", 0.025, 2600)
        k += 1
        t += step_dur
    out = buf[: int(seconds * SR)] * MUSIC_BUS
    nf = min(len(out), int(fade * SR))
    if nf:
        out[-nf:] *= np.linspace(1, 0, nf)
    return out


if __name__ == "__main__":
    import sys
    import wave
    name, sec = sys.argv[1], float(sys.argv[2])
    x = render(name, sec)
    x = x / (np.abs(x).max() or 1) * 0.9
    with wave.open(sys.argv[3], "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
