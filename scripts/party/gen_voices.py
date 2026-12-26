# ruff: noqa: E501
"""Stimmen fuer Lumi, Nyx, Tay und Rex (kurze Ausrufe zu den Reaktionen in den Reels).

Erzeugt mit Kokoro-82M (freies Sprachmodell, Apache-2.0, synthetische Stimmen, kein Stimmenklon)
ueber kokoro-onnx. Einmalig lokal ausfuehren; die WAVs liegen danach in assets/party/voices/.

    pip install kokoro-onnx soundfile scipy
    # Modell: kokoro-v1.0.onnx + voices-v1.0.bin (github.com/thewh1teagle/kokoro-onnx, Releases)
    python scripts/party/gen_voices.py --model DIR
"""
import argparse
import os

import numpy as np
from scipy.signal import resample_poly

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "assets", "party", "voices")
SR = 22050

# Figur -> Kokoro-Stimme, Tonhoehe (Faktor, >1 = hoeher/cartoonhafter), Tempo
VOICES = {
    "lumi": ("af_bella", 1.16, 1.15),   # STAR PRINCESS: hell, quirlig
    "nyx": ("af_nicole", 1.06, 1.05),   # MOON PRINCESS: cool, leicht hauchig
    "sol": ("am_puck", 1.08, 1.15),     # TAY, SKY HERO: jung, frech
    "rex": ("am_fenrir", 0.94, 1.05),   # WILD RIVAL: tief, rau
}

# Sprechblasen-Wort (wie in partykit.REACTIONS) -> gesprochener Text
LINES = {
    "YES!": "Yes!", "HAHA": "Ha ha!", "NICE!": "Nice!", "WOO!": "Woo hoo!",
    "GO!": "Go go go!", "YEAH!": "Yeah!",
    "NO!": "No!", "OOPS": "Oops!", "EEK!": "Eek!", "WHAT?": "What?!",
    "NOOO": "Nooo!", "BYE..": "Bye bye!", "UGH..": "Ugh!",
    "HEHE": "Hehe!", "EASY": "Too easy!", "GOTCHA": "Gotcha!",
    "WIN": "Yay! I win!",
}


def slug(word):
    return "".join(c for c in word.lower() if c.isalnum()) or "x"


def pitch(audio, sr, factor):
    """Tonhoehe veraendern (durch Umrechnen der Abtastrate; wird dabei auch etwas schneller)."""
    up, down = 100, int(round(100 * factor))
    return resample_poly(audio, up, down), sr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Ordner mit kokoro-v1.0.onnx und voices-v1.0.bin")
    args = ap.parse_args()
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(os.path.join(args.model, "kokoro-v1.0.onnx"), os.path.join(args.model, "voices-v1.0.bin"))
    os.makedirs(OUT, exist_ok=True)
    for key, (voice, factor, speed) in VOICES.items():
        for word, text in LINES.items():
            a, sr = k.create(text, voice=voice, speed=speed, lang="en-us")
            a, sr = pitch(np.asarray(a, dtype=np.float64), sr, factor)
            a = resample_poly(a, SR, sr) if sr != SR else a
            # Stille am Rand kappen, normalisieren, kurz ein-/ausblenden
            idx = np.where(np.abs(a) > 0.02)[0]
            if len(idx):
                a = a[max(0, idx[0] - 200): idx[-1] + 800]
            a = a / (np.abs(a).max() or 1) * 0.9
            fade = min(400, len(a) // 4)
            a[:fade] *= np.linspace(0, 1, fade)
            a[-fade:] *= np.linspace(1, 0, fade)
            path = os.path.join(OUT, f"{key}_{slug(word)}.wav")
            sf.write(path, a.astype(np.float32), SR, subtype="PCM_16")
            print(path, f"{len(a) / SR:.2f}s")


if __name__ == "__main__":
    main()
