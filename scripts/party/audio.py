"""Kleiner Chiptune-Synthesizer (Rechteck, Dreieck, Rauschen) fuer die Party-Reels."""
import numpy as np

SR = 44100
NOTES = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def freq(note):
    """'A4' -> 440 Hz, 'C#5' usw."""
    name, octave = note[:-1], int(note[-1])
    return 440.0 * 2 ** ((NOTES[name] - 9) / 12 + octave - 4)


def env(n, attack=0.005, release=0.06):
    e = np.ones(n)
    a, r = int(attack * SR), int(release * SR)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r and r < n:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def tone(f, dur, wave="square", vol=0.2, duty=0.5, slide=0.0, release=0.06):
    n = int(dur * SR)
    t = np.arange(n) / SR
    fr = f * (1 + slide * t / max(dur, 1e-6))
    ph = np.cumsum(fr) / SR
    if wave == "square":
        x = np.where((ph % 1.0) < duty, 1.0, -1.0)
    elif wave == "triangle":
        x = 4 * np.abs((ph % 1.0) - 0.5) - 1
    else:
        x = np.random.default_rng(int(f)).uniform(-1, 1, n)
    return x * env(n, release=release) * vol


def noise(dur, vol=0.2, release=0.05, seed=1):
    n = int(dur * SR)
    x = np.random.default_rng(seed).uniform(-1, 1, n)
    return x * env(n, release=release) * np.linspace(1, 0.2, n) * vol


class Track:
    def __init__(self, seconds):
        self.buf = np.zeros(int(seconds * SR) + SR)

    def add(self, t, sig):
        i = int(t * SR)
        j = min(len(self.buf), i + len(sig))
        if j > i:
            self.buf[i:j] += sig[: j - i]

    def seq(self, t0, notes, step, wave="square", vol=0.15, duty=0.5, gate=0.85):
        """notes: Liste aus Notennamen oder None (Pause)."""
        for k, n in enumerate(notes):
            if n:
                self.add(t0 + k * step, tone(freq(n), step * gate, wave, vol, duty))

    def render(self, seconds):
        x = self.buf[: int(seconds * SR)]
        peak = np.abs(x).max() or 1
        x = x / max(peak, 1.0) * 0.9
        return (np.clip(x, -1, 1) * 32767).astype(np.int16)
