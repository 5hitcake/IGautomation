"""Wartungsskript (einmalig/gelegentlich von Hand ausgefuehrt, NICHT im Daily-Workflow):
erzeugt rein synthetische, melodische Trap/EDM-Beats fuer assets/music/ - komplett per
NumPy synthetisiert (Pluck-Arpeggio-Melodie + 808-Bass + Kick/Clap/Hi-Hats), also
lizenzfrei. Ersetzt die vorherigen, zu simplen Ambient-Pad-Tracks.
generate_quote_reel.py waehlt die Tracks hier automatisch aus.

Benoetigt numpy (siehe requirements.txt) und ffmpeg (fuer die MP3-Kodierung).
"""
import math
import os
import subprocess
import tempfile
import wave

import numpy as np
from common import MUSIC_DIR

SR = 44100
BPM = 140
STEP_DUR = 60 / BPM / 4  # eine 16tel-Note
BARS_PER_LOOP = 4
STEPS_PER_BAR = 16
REPEATS = 4  # 4x die Akkordfolge -> ca. 27s Gesamtlaenge


def midi_to_freq(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def env_exp_decay(n_samples, attack_samples, decay_tau_samples):
    t = np.arange(n_samples)
    attack = np.clip(t / max(1, attack_samples), 0, 1)
    decay = np.exp(-t / decay_tau_samples)
    return attack * decay


def make_pluck(freq, duration_s):
    n = int(SR * duration_s)
    t = np.arange(n) / SR
    tone = np.sin(2 * math.pi * freq * t) + 0.5 * np.sin(2 * math.pi * freq * 2 * t) + 0.25 * np.sin(
        2 * math.pi * freq * 3 * t
    )
    tone /= 1.75
    env = env_exp_decay(n, attack_samples=int(SR * 0.003), decay_tau_samples=int(SR * 0.35))
    return tone * env


def make_808(freq, duration_s):
    n = int(SR * duration_s)
    t = np.arange(n) / SR
    glide = 1 + 0.6 * np.exp(-t / 0.05)
    phase = 2 * math.pi * freq * glide.cumsum() / SR
    tone = np.sin(phase)
    env = env_exp_decay(n, attack_samples=int(SR * 0.005), decay_tau_samples=int(SR * 0.45))
    return tone * env


def make_kick(duration_s=0.18):
    n = int(SR * duration_s)
    t = np.arange(n) / SR
    freq = 150 * np.exp(-t / 0.035) + 45
    phase = 2 * math.pi * freq.cumsum() / SR
    tone = np.sin(phase)
    env = env_exp_decay(n, attack_samples=int(SR * 0.001), decay_tau_samples=int(SR * 0.09))
    click = (np.random.default_rng(1).standard_normal(n) * env_exp_decay(n, 1, int(SR * 0.004))) * 0.15
    return tone * env + click


def _bandpass_noise(n, low_hz, high_hz, seed):
    noise = np.random.default_rng(seed).standard_normal(n)
    spectrum = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, d=1 / SR)
    mask = (freqs >= low_hz) & (freqs <= high_hz)
    spectrum[~mask] = 0
    return np.fft.irfft(spectrum, n)


def make_hihat(duration_s=0.05, seed=0):
    n = int(SR * duration_s)
    noise = _bandpass_noise(n, 7000, 16000, seed)
    env = env_exp_decay(n, attack_samples=1, decay_tau_samples=int(SR * 0.012))
    return noise * env


def make_clap(duration_s=0.15, seed=0):
    n = int(SR * duration_s)
    noise = _bandpass_noise(n, 1200, 5000, seed)
    env = env_exp_decay(n, attack_samples=1, decay_tau_samples=int(SR * 0.05))
    return noise * env


def mix_at(buffer, sound, start_sample, gain=1.0):
    end = start_sample + len(sound)
    if end > len(buffer):
        sound = sound[: len(buffer) - start_sample]
        end = len(buffer)
    buffer[start_sample:end] += sound[: end - start_sample] * gain


# Je 4 Akkorde (Grundton-MIDI-Bass, [Terz/Quint-Noten]) - typische emotionale
# Trap-Moll-Progressionen (i - VI - III - VII).
CHORD_SETS = {
    "am": [
        {"bass": 33, "notes": [57, 60, 64]},  # Am
        {"bass": 29, "notes": [53, 57, 60]},  # F
        {"bass": 36, "notes": [60, 64, 67]},  # C
        {"bass": 31, "notes": [55, 59, 62]},  # G
    ],
    "dm": [
        {"bass": 38, "notes": [62, 65, 69]},  # Dm
        {"bass": 34, "notes": [58, 62, 65]},  # Bb
        {"bass": 29, "notes": [53, 57, 60]},  # F
        {"bass": 36, "notes": [60, 64, 67]},  # C
    ],
    "em": [
        {"bass": 40, "notes": [64, 67, 71]},  # Em
        {"bass": 36, "notes": [60, 64, 67]},  # C
        {"bass": 43, "notes": [67, 71, 74]},  # G
        {"bass": 38, "notes": [62, 66, 69]},  # D
    ],
}

# Arpeggio-Patterns ueber 8 Achtel-Slots (Indizes in "notes", None = Pause) -
# werden pro Akkord wiederholt abgespielt, klingen wie eine durchlaufende
# Melodie ueber der sich aendernden Harmonie.
ARPEGGIO_PATTERNS = {
    "bounce": [2, None, 1, 0, 2, 0, 1, None],
    "rise": [0, 1, 2, 1, 0, None, 2, None],
    "stepdown": [2, 1, 0, None, 2, None, 1, 0],
}

KICK_STEPS = {0, 10}
CLAP_STEPS = {4, 12}
HIHAT_STEPS = set(range(STEPS_PER_BAR))  # jede 16tel, mit Velocity-Variation


def build_track(chords, pattern, seed=0):
    total_steps = STEPS_PER_BAR * BARS_PER_LOOP * REPEATS
    total_samples = int(total_steps * STEP_DUR * SR) + SR
    buffer = np.zeros(total_samples)
    rng = np.random.default_rng(seed)

    step_i = 0
    for _repeat in range(REPEATS):
        for bar, chord in enumerate(chords):
            bass_freq = midi_to_freq(chord["bass"])
            bass_sound = make_808(bass_freq, duration_s=STEP_DUR * STEPS_PER_BAR * 0.9)
            mix_at(buffer, bass_sound, int(step_i * STEP_DUR * SR), gain=0.8)

            for eighth in range(8):
                note_idx = pattern[eighth]
                if note_idx is not None:
                    freq = midi_to_freq(chord["notes"][note_idx] + 12)
                    pluck = make_pluck(freq, duration_s=0.3)
                    start = int((step_i + eighth * 2) * STEP_DUR * SR)
                    mix_at(buffer, pluck, start, gain=0.5)

            for step in range(STEPS_PER_BAR):
                start = int((step_i + step) * STEP_DUR * SR)
                if step in KICK_STEPS:
                    mix_at(buffer, make_kick(), start, gain=0.9)
                if step in CLAP_STEPS:
                    mix_at(buffer, make_clap(seed=seed + step), start, gain=0.55)
                if step in HIHAT_STEPS:
                    velocity = 0.35 if step % 4 == 0 else 0.18 + 0.1 * rng.random()
                    mix_at(buffer, make_hihat(seed=seed + step + 100), start, gain=velocity)

            step_i += STEPS_PER_BAR

    # Fade-in/-out, sanftes Soft-Clipping gegen Uebersteuerung bei Summierung
    fade_in = int(SR * 0.3)
    fade_out = int(SR * 1.5)
    buffer[:fade_in] *= np.linspace(0, 1, fade_in)
    buffer[-fade_out:] *= np.linspace(1, 0, fade_out)
    peak = np.max(np.abs(buffer)) or 1.0
    buffer = np.tanh(buffer / peak * 1.4) * 0.9
    return buffer


def write_wav(buffer, path):
    pcm = np.clip(buffer, -1.0, 1.0)
    pcm16 = (pcm * 32767).astype(np.int16)
    with wave.open(path, "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SR)
        wav_file.writeframes(pcm16.tobytes())


def encode_mp3(wav_path, mp3_path):
    subprocess.run(
        ["ffmpeg", "-y", "-i", wav_path, "-c:a", "libmp3lame", "-b:a", "128k", mp3_path],
        check=True,
        capture_output=True,
    )


TRACKS = [
    {"name": "trap_melodic_am_bounce", "chords": "am", "pattern": "bounce", "seed": 1},
    {"name": "trap_melodic_dm_rise", "chords": "dm", "pattern": "rise", "seed": 8},
    {"name": "trap_melodic_em_stepdown", "chords": "em", "pattern": "stepdown", "seed": 15},
]


def main():
    os.makedirs(MUSIC_DIR, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp_dir:
        for track in TRACKS:
            name = track["name"]
            print(f"Erstelle {name}...")
            buffer = build_track(
                CHORD_SETS[track["chords"]], ARPEGGIO_PATTERNS[track["pattern"]], seed=track["seed"]
            )
            wav_path = os.path.join(tmp_dir, f"{name}.wav")
            mp3_path = os.path.join(MUSIC_DIR, f"{name}.mp3")
            write_wav(buffer, wav_path)
            encode_mp3(wav_path, mp3_path)
            print(f"Gespeichert: {mp3_path}")
    print(f"{len(TRACKS)} Trap/EDM-Tracks erstellt.")


if __name__ == "__main__":
    main()
