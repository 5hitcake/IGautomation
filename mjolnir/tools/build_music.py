"""Cut the recorded soundtrack (assets/raw/music/*.mp3) into seamless loops for the game.

Each track takes a stretch of whole bars from its full-energy middle (after any intro, before the fade-out),
and its last LOOP_XF seconds are crossfaded (equal power) into its first, so the loop runs without a seam.
Writes assets/sounds/music_<name>.mp3 (stereo, 80 kbit/s) and assets/sounds/music.json with each loop's
length in seconds; tools/embed_assets.py then embeds both into index.html.
Usage: python3 mjolnir/tools/build_music.py
"""
import re, json
import pathlib
import subprocess

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / 'assets' / 'raw' / 'music'
OUT = ROOT / 'assets' / 'sounds'
SR = 44100
LOOP_XF = 1.5
TARGET_LUFS = -12.0
# name: (source, start s, bpm, bars, beats per bar)
TRACKS = {
    'hero': ('heldenthema_b.mp3', 4.0, 103, 28, 4),
    'adventure': ('abenteuer.mp3', 60.0, 144, 42, 4),
    'vanaheim': ('vanaheim.mp3', 10.0, 103, 26, 4),
    'anthem': ('anthem.mp3', 0.0, 100, 1, 4),
    'cold': ('kaelte_und_tod.mp3', 6.5, 99, 25, 4),
    'fire': ('feuer_und_sturm.mp3', 2.0, 112, 30, 4),
    'rainbow': ('regenbogen_bier.mp3', 13.0, 152, 7, 4),
    'menu': ('menu_lyria.mp3', 0.0, 120, 64, 4),  # title screen: Google Lyria 3.5 via Pollinations
    'asgard': ('asgard_elevenlabs.mp3', 0.0, 96, 24, 4),  # Asgard, the last realm: epic but warm, the homecoming at the end of the adventure (ElevenLabs Music v2.5 via Pollinations)
    'valhalla': ('valhalla_elevenlabs.mp3', 0.0, 112, 28, 4),  # the hidden Valhalla diamond realm: a triumphant golden-halls theme, ElevenLabs Music v2.5 via Pollinations
    # every realm has its own track now (ElevenLabs Music v2.5 via Pollinations); the two older recordings keep only
    # the realm they fit best, at their own pitch: 'cold' for Niflheim, 'fire' for Muspelheim
    'jotunheim': ('jotunheim_elevenlabs.mp3', 0.0, 100, 24, 4),
    'ironwood': ('ironwood_elevenlabs.mp3', 0.0, 108, 26, 4),
    'helheim': ('helheim_elevenlabs.mp3', 0.0, 92, 20, 4),
    'sea': ('sea_elevenlabs.mp3', 0.0, 116, 32, 4),
    'svartalfheim': ('svartalfheim_elevenlabs.mp3', 0.0, 104, 24, 4),
}
# hand-found seams (start s, loop length s) where a track's own repetition lines up: found by comparing
# 6 s of spectrum and loudness around every pair of points and then aligning the beats at the best pair
SEAMS = {  # found with tools/find_loop.py
    'hero': (11.447, 55.4522),
    'adventure': (110.016, 51.4380),
    'vanaheim': (21.107, 41.7205),
    'anthem': (68.429, 46.2280),
    'cold': (20.0, 43.1844),  # the build-up to the final climax made the bar-count loop jump from loud to quiet
    'fire': (21.664, 47.0756),
    'menu': (33.588, 128.0),  # the seam found at 25.6 s, started 8 s later so the menu does not open on a hit
    'asgard': (35.132, 59.9989),
    'valhalla': (35.689, 60.0033),
    'jotunheim': (41.401, 57.6044),
    'ironwood': (8.104, 57.7669),
    'helheim': (59.722, 52.1999),
    'sea': (19.946, 66.2001),
    'svartalfheim': (44.675, 55.3825),
}


def load(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


meta = {}
for name, (src, start, bpm, bars, bpb) in TRACKS.items():
    a = load(RAW / src)
    L = int(round(bars * bpb * 60 / bpm * SR))
    if name in SEAMS: start, L = SEAMS[name][0], int(round(SEAMS[name][1] * SR))
    xf = int((LOOP_XF if name != 'rainbow' else .5) * SR)
    s0 = int(start * SR)
    seg = a[s0:s0 + L + xf]
    assert len(seg) == L + xf, f'{name}: source too short'
    out = seg[:L].copy()
    t = np.linspace(0, np.pi / 2, xf)[:, None]
    out[:xf] = seg[:xf] * np.sin(t) + seg[L:L + xf] * np.cos(t)
    # every track at the same loudness (-12 LUFS integrated), so no realm sounds quieter than the next; the few peaks
    # that would pass 0.9 are rounded off softly instead of clipping
    out *= .92 / max(1e-6, np.abs(out).max())
    m = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-af', 'ebur128', '-f', 'null', '-'],
                       input=out.astype(np.float32).tobytes(), capture_output=True).stderr.decode()
    lufs = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', m)[-1])
    out *= 10 ** ((TARGET_LUFS - lufs) / 20)
    hot = np.abs(out) > .9
    out[hot] = np.sign(out[hot]) * (.9 + .09 * np.tanh((np.abs(out[hot]) - .9) / .09))
    dst = OUT / f'music_{name}.mp3'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-',
                    '-b:a', '80k', '-ar', str(SR), str(dst)], input=out.astype(np.float32).tobytes(), check=True)
    meta[name] = round(L / SR, 5)
    print(f'{name}: {L / SR:.1f}s loop, {dst.stat().st_size // 1024} KB')
(OUT / 'music.json').write_text(json.dumps(meta))
