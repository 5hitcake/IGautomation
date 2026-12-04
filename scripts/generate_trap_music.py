"""Wartungsskript (einmalig/gelegentlich von Hand ausgefuehrt, NICHT im Daily-Workflow):
erzeugt rein synthetische, melodische Trap/EDM-Beats fuer assets/music/ - komplett per
NumPy/SciPy synthetisiert (Pluck-Arpeggio-Melodie + 808-Bass + Kick/Clap/Hi-Hats,
Sidechain-Pumping, algorithmischer Reverb, Mastering-Kompression), also lizenzfrei.

Benoetigt numpy, scipy (siehe requirements.txt) und ffmpeg (fuer die MP3-Kodierung).
"""
import math
import os
import subprocess
import tempfile
import wave

import numpy as np
from common import MUSIC_DIR
from scipy.signal import butter, fftconvolve, lfilter

SR = 44100
BPM = 140
STEP_DUR = 60 / BPM / 4  # eine 16tel-Note
BARS_PER_LOOP = 4
STEPS_PER_BAR = 16
REPEATS = 4  # 4x die Akkordfolge -> ca. 27s Gesamtlaenge

HUMANIZE_TIMING_S = 0.006  # max. zufaelliger Zeitversatz pro Hit (Mikro-Timing)


def midi_to_freq(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def env_exp_decay(n_samples, attack_samples, decay_tau_samples):
    t = np.arange(n_samples)
    attack = np.clip(t / max(1, attack_samples), 0, 1)
    decay = np.exp(-t / decay_tau_samples)
    return attack * decay


def warm_lowpass(x, cutoff_hz, order=2):
    b, a = butter(order, cutoff_hz / (SR / 2), btype="low")
    return lfilter(b, a, x)


# --------------------------------------------------------------------------- Instrumente

def make_pluck(freq, duration_s, rng):
    """Pluck/Bell-Lead: zwei leicht verstimmte Oszillatoren (Chorus-Breite), Obertoene
    klingen schneller aus als der Grundton (natuerlicher Pluck-Charakter), dezentes
    Vibrato, kurzer Anschlag-Transient, warmer Tiefpass."""
    n = int(SR * duration_s)
    t = np.arange(n) / SR
    vibrato = 1 + 0.003 * np.sin(2 * math.pi * 5 * t)
    tone = np.zeros(n)
    fundamental_env = env_exp_decay(n, int(SR * 0.003), int(SR * 0.4))
    h2_env = env_exp_decay(n, int(SR * 0.002), int(SR * 0.16))
    h3_env = env_exp_decay(n, int(SR * 0.001), int(SR * 0.08))
    for detune in (0.9965, 1.0035):
        f = freq * detune * vibrato
        phase = 2 * math.pi * np.cumsum(f) / SR
        tone += np.sin(phase) * fundamental_env
        tone += 0.35 * np.sin(2 * phase) * h2_env
        tone += 0.12 * np.sin(3 * phase) * h3_env
    tone /= 2
    click_n = min(n, int(SR * 0.006))
    if click_n > 0:
        click_env = env_exp_decay(click_n, 1, int(SR * 0.003))
        tone[:click_n] += rng.standard_normal(click_n) * click_env * 0.2
    return warm_lowpass(tone, 3200)


def make_808(freq, duration_s):
    """808-Bass: Pitch-Glide beim Einsatz, Sub-Oktave fuer Gewicht, sanfte Saettigung
    und Tiefpass fuer den typischen warmen, runden 808-Sound."""
    n = int(SR * duration_s)
    t = np.arange(n) / SR
    glide = 1 + 0.6 * np.exp(-t / 0.05)
    inst_freq = freq * glide
    phase = 2 * math.pi * np.cumsum(inst_freq) / SR
    tone = np.sin(phase) + 0.3 * np.sin(phase / 2)
    env = env_exp_decay(n, int(SR * 0.005), int(SR * 0.5))
    mix = np.tanh(tone * env * 1.6) * 0.8
    return warm_lowpass(mix, 650)


def make_kick(duration_s=0.22, seed=1):
    n = int(SR * duration_s)
    t = np.arange(n) / SR
    freq = 150 * np.exp(-t / 0.035) + 45
    phase = 2 * math.pi * np.cumsum(freq) / SR
    env = env_exp_decay(n, int(SR * 0.001), int(SR * 0.11))
    tone = np.sin(phase) * env
    click_n = min(n, int(SR * 0.004))
    click = np.random.default_rng(seed).standard_normal(click_n) * env_exp_decay(click_n, 1, int(SR * 0.002))
    tone[:click_n] += click * 0.3
    return np.tanh(tone * 1.5) * 0.95


def _bandpass_noise(n, low_hz, high_hz, seed):
    noise = np.random.default_rng(seed).standard_normal(n)
    spectrum = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, d=1 / SR)
    mask = (freqs >= low_hz) & (freqs <= high_hz)
    spectrum[~mask] = 0
    return np.fft.irfft(spectrum, n)


def make_hihat(duration_s=0.05, seed=0, open_hat=False):
    if open_hat:
        duration_s = 0.16
    n = int(SR * duration_s)
    noise = _bandpass_noise(n, 7000, 16000, seed)
    decay_tau = int(SR * (0.07 if open_hat else 0.012))
    env = env_exp_decay(n, 1, decay_tau)
    return noise * env


def make_clap(duration_s=0.15, seed=0):
    n = int(SR * duration_s)
    noise = _bandpass_noise(n, 1200, 5000, seed)
    env = env_exp_decay(n, 1, int(SR * 0.05))
    return noise * env


def mix_at(buffer, sound, start_sample, gain=1.0):
    start_sample = max(0, start_sample)
    end = start_sample + len(sound)
    if end > len(buffer):
        sound = sound[: len(buffer) - start_sample]
        end = len(buffer)
    if end <= start_sample:
        return
    buffer[start_sample:end] += sound[: end - start_sample] * gain


# --------------------------------------------------------------------------- Effekte

def sidechain_envelope(total_samples, kick_samples, depth=0.5, release_s=0.16):
    """Pumpendes 'Ducking' auf Bass/Pad bei jedem Kick - klassischer EDM/Trap-Effekt,
    der Platz fuer den Kick schafft und den Track 'atmen' laesst."""
    env = np.ones(total_samples)
    release_n = int(SR * release_s)
    curve = depth + (1 - depth) * (np.arange(release_n) / release_n) ** 1.6
    for start in kick_samples:
        end = min(total_samples, start + release_n)
        length = end - start
        if length > 0:
            env[start:end] = np.minimum(env[start:end], curve[:length])
    return env


def make_impulse_response(duration_s, decay, seed):
    n = int(SR * duration_s)
    noise = np.random.default_rng(seed).standard_normal(n)
    env = np.exp(-decay * np.arange(n) / n)
    ir = noise * env
    peak = np.max(np.abs(ir)) or 1.0
    return ir / peak


def soft_master_compress(x, threshold=0.28, ratio=3.0, window=600):
    kernel = np.ones(window) / window
    rms = np.sqrt(np.clip(fftconvolve(x**2, kernel, mode="same"), 0, None)) + 1e-9
    gain = np.ones_like(rms)
    over = rms > threshold
    gain[over] = (threshold + (rms[over] - threshold) / ratio) / rms[over]
    smooth = np.ones(300) / 300
    gain = fftconvolve(gain, smooth, mode="same")
    return x * gain


# --------------------------------------------------------------------------- Komposition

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
OPEN_HAT_STEP = 14


def build_track(chords, pattern, seed=0):
    rng = np.random.default_rng(seed)
    total_steps = STEPS_PER_BAR * BARS_PER_LOOP * REPEATS
    total_samples = int(total_steps * STEP_DUR * SR) + SR
    bass_pluck_bus = np.zeros(total_samples)  # wird sidechain-geduckt
    drum_bus = np.zeros(total_samples)  # bleibt unberuehrt (Punch)
    kick_positions = []

    def jitter():
        return int(rng.uniform(-HUMANIZE_TIMING_S, HUMANIZE_TIMING_S) * SR)

    step_i = 0
    for _repeat in range(REPEATS):
        for bar, chord in enumerate(chords):
            bass_freq = midi_to_freq(chord["bass"])
            bass_sound = make_808(bass_freq, duration_s=STEP_DUR * STEPS_PER_BAR * 0.9)
            mix_at(bass_pluck_bus, bass_sound, int(step_i * STEP_DUR * SR), gain=0.8)

            for eighth in range(8):
                note_idx = pattern[eighth]
                if note_idx is not None:
                    freq = midi_to_freq(chord["notes"][note_idx] + 12)
                    pluck = make_pluck(freq, duration_s=0.3, rng=rng)
                    start = int((step_i + eighth * 2) * STEP_DUR * SR) + jitter()
                    velocity = 0.42 + 0.1 * rng.random()
                    mix_at(bass_pluck_bus, pluck, start, gain=velocity)

            for step in range(STEPS_PER_BAR):
                start = int((step_i + step) * STEP_DUR * SR)
                if step in KICK_STEPS:
                    mix_at(drum_bus, make_kick(seed=int(rng.integers(0, 1_000_000))), start, gain=0.9)
                    kick_positions.append(start)
                if step in CLAP_STEPS:
                    mix_at(
                        drum_bus,
                        make_clap(seed=int(rng.integers(0, 1_000_000))),
                        start + jitter(),
                        gain=0.5,
                    )
                if step == OPEN_HAT_STEP and bar % 2 == 1:
                    mix_at(
                        drum_bus,
                        make_hihat(seed=int(rng.integers(0, 1_000_000)), open_hat=True),
                        start + jitter(),
                        gain=0.3,
                    )
                else:
                    velocity = 0.32 if step % 4 == 0 else 0.15 + 0.1 * rng.random()
                    mix_at(
                        drum_bus,
                        make_hihat(seed=int(rng.integers(0, 1_000_000))),
                        start + jitter(),
                        gain=velocity,
                    )

            step_i += STEPS_PER_BAR

    duck = sidechain_envelope(total_samples, kick_positions)
    mono = bass_pluck_bus * duck + drum_bus

    # Stereo-Reverb: zwei unabhaengige Impulsantworten pro Kanal -> natuerliche Breite
    ir_l = make_impulse_response(duration_s=1.4, decay=3.2, seed=seed + 500)
    ir_r = make_impulse_response(duration_s=1.4, decay=3.2, seed=seed + 501)
    wet_l = fftconvolve(mono, ir_l)[:total_samples]
    wet_r = fftconvolve(mono, ir_r)[:total_samples]
    wet_l /= (np.max(np.abs(wet_l)) or 1.0)
    wet_r /= (np.max(np.abs(wet_r)) or 1.0)
    dry_peak = np.max(np.abs(mono)) or 1.0
    left = mono + 0.16 * wet_l * dry_peak
    right = mono + 0.16 * wet_r * dry_peak

    left = soft_master_compress(left)
    right = soft_master_compress(right)

    stereo = np.stack([left, right], axis=1)
    fade_in = int(SR * 0.3)
    fade_out = int(SR * 1.5)
    stereo[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    stereo[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    peak = np.max(np.abs(stereo)) or 1.0
    stereo = np.tanh(stereo / peak * 1.3) * 0.9
    return stereo


def write_wav(stereo, path):
    pcm = np.clip(stereo, -1.0, 1.0)
    pcm16 = (pcm * 32767).astype(np.int16)
    with wave.open(path, "w") as wav_file:
        wav_file.setnchannels(2)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SR)
        wav_file.writeframes(pcm16.tobytes())


def encode_mp3(wav_path, mp3_path):
    subprocess.run(
        ["ffmpeg", "-y", "-i", wav_path, "-c:a", "libmp3lame", "-b:a", "160k", mp3_path],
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
            stereo = build_track(
                CHORD_SETS[track["chords"]], ARPEGGIO_PATTERNS[track["pattern"]], seed=track["seed"]
            )
            wav_path = os.path.join(tmp_dir, f"{name}.wav")
            mp3_path = os.path.join(MUSIC_DIR, f"{name}.mp3")
            write_wav(stereo, wav_path)
            encode_mp3(wav_path, mp3_path)
            print(f"Gespeichert: {mp3_path}")
    print(f"{len(TRACKS)} Trap/EDM-Tracks erstellt.")


if __name__ == "__main__":
    main()
