"""Find the beat grid of every looped soundtrack track, so lightning can strike on the beat.

For each track in build_music.TRACKS it reads assets/sounds/music_<name>.mp3 (the finished loop), builds an onset
envelope weighted towards drums (low and mid bands), folds it at the track's beat length and takes the phase where the
onsets pile up. The tempo is refined around the nominal BPM so that a whole number of beats fills the loop.
Writes assets/sounds/music_beats.json ({name: [beat seconds, first beat seconds]}), embedded as MUSIC_BEAT.
"""
import json, pathlib, re, subprocess, sys
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
SR = 22050; HOP = 256
src = (ROOT / 'tools' / 'build_music.py').read_text()
TRACKS = dict(re.findall(r"'(\w+)': \('[^']+', [\d.]+, (\d+),", src))
meta = json.loads((ROOT / 'assets' / 'sounds' / 'music.json').read_text())
out = {}
for name, bpm in TRACKS.items():
    if name in ('rainbow', 'menu'): continue
    f = ROOT / 'assets' / 'sounds' / f'music_{name}.mp3'
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    i0 = 0
    while i0 < min(len(x), 2000) and abs(x[i0]) < .002: i0 += 1
    x = x[i0:]
    loop = meta[name]; x = x[:int(loop * SR)]
    N = 1024
    fr = np.array([np.abs(np.fft.rfft(x[i:i + N] * np.hanning(N)))[:120] for i in range(0, len(x) - N, HOP)])  # up to ~2.6 kHz
    flux = np.maximum(0, np.diff(np.log1p(fr), axis=0)).sum(1)
    flux = np.concatenate([[0], flux]); flux -= np.convolve(flux, np.ones(31) / 31, 'same'); flux = np.maximum(flux, 0)
    fps = SR / HOP; t = np.arange(len(flux)) / fps
    # the nominal BPM of a recording is only a hint (one of them really runs at ~130): every whole number of beats
    # between 70 and 160 BPM is tried, and the grid whose beats catch the most onsets above chance wins
    best = None
    for beats in range(max(1, int(loop / (60 / 70))), int(loop / (60 / 160)) + 1):
        bl = loop / beats
        for ph in np.arange(0, bl, .01):
            k = np.round((t - ph) / bl); d = np.abs(t - ph - k * bl)
            hit = flux[d < .03].sum() / flux.sum(); lift = hit / (.06 / bl)
            if best is None or lift > best[0]: best = (lift, bl, ph, beats, hit)
    lift, bl, ph, beats, score = best
    # fine phase
    for p2 in np.arange(max(0, ph - .01), ph + .01, .001):
        k = np.round((t - p2) / bl); d = np.abs(t - p2 - k * bl); h = flux[d < .03].sum() / flux.sum()
        if h > score: score, ph = h, p2
    out[name] = [round(bl, 5), round(ph, 4)]
    print(f'{name:13s} {60 / bl:6.1f} bpm (nominal {bpm})  {beats:3d} beats  first beat {ph:.3f}s  onsets on the grid {score:.0%}, {lift:.1f}x chance')
(ROOT / 'assets' / 'sounds' / 'music_beats.json').write_text(json.dumps(out))   # embedded as MUSIC_BEAT by tools/embed_assets.py
