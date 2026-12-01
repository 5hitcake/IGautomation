"""Wartungsskript (einmalig/gelegentlich von Hand ausgefuehrt, NICHT im Daily-Workflow):
erzeugt ein paar ruhige, rein synthetische Ambient-Pad-Tracks fuer assets/music/ -
komplett per ffmpeg aus Sinustoenen generiert, also lizenzfrei (kein Download von
echter Musik noetig/erlaubt). generate_quote_reel.py waehlt sie automatisch aus.

Klang: mehrere leise Sinustoene eines Akkords uebereinandergelegt (Pad), mit
Chorus/Lowpass fuer Waerme und Haas-Stereo-Verbreiterung. Bewusst neutral/ambient
gehalten, damit es unter jedem Zitat funktioniert.
"""
import os
import subprocess

from common import MUSIC_DIR

DURATION = 28
FADE_IN = 3
FADE_OUT = 5

# Je ein ruhiger Akkord (Grundton + Terz/Quint/Oktave) in Hz, tief/warm gehalten.
MOODS = {
    "ambient_ruhig_warm": [130.81, 164.81, 196.00, 261.63],      # C-Dur, tief
    "ambient_sanft_hell": [146.83, 185.00, 220.00, 293.66],      # D-Dur
    "ambient_tief_beruhigend": [110.00, 130.81, 164.81, 220.00],  # A-moll, sehr tief
    "ambient_hoffnungsvoll": [174.61, 220.00, 261.63, 349.23],    # F-Dur
}

WEIGHTS = ["1.0", "0.8", "0.7", "0.5"]


def build_track(frequencies, output_path):
    cmd = ["ffmpeg", "-y"]
    for freq in frequencies:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency={freq}:duration={DURATION}"]

    inputs = "".join(f"[{i}:a]" for i in range(len(frequencies)))
    weights = " ".join(WEIGHTS[: len(frequencies)])
    fade_out_start = DURATION - FADE_OUT
    filter_complex = (
        f"{inputs}amix=inputs={len(frequencies)}:duration=longest:weights={weights}[mix];"
        "[mix]chorus=0.6:0.9:55:0.4:0.25:2,lowpass=f=3000,"
        f"afade=t=in:st=0:d={FADE_IN},afade=t=out:st={fade_out_start}:d={FADE_OUT},"
        "volume=0.8,haas[a]"
    )
    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[a]",
        "-c:a", "libmp3lame", "-b:a", "96k",
        output_path,
    ]
    subprocess.run(cmd, check=True)


def main():
    os.makedirs(MUSIC_DIR, exist_ok=True)
    for name, frequencies in MOODS.items():
        output_path = os.path.join(MUSIC_DIR, f"{name}.mp3")
        print(f"Erstelle {output_path}...")
        build_track(frequencies, output_path)
    print(f"{len(MOODS)} Ambient-Tracks erstellt.")


if __name__ == "__main__":
    main()
