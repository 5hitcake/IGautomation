"""Party-Reel, Minispiel 1: NEON RALLY - 4-Spieler-Arcade-Rennen von oben.

Ablauf (ca. 22 s, 1080x1920, 30 fps):
  1. Intro: die vier Spieler (Lumi, Nyx, Sol, Rex) - "WHO WINS?" mit Tipp-Countdown
  2. Countdown 3-2-1-GO auf der Strecke
  3. Rennen: vier Autos in Spielerfarbe, Oelflecken (Dreher) und Boost-Felder;
     kurz vor dem Ziel Zeitlupe
  4. Ergebnis: Sieger jubelt, Platzierung mit Punkten

Die Figuren selbst fahren nicht mit - sie sind die Spieler, die Autos (P1-P4)
sind ihre Spielsteine. Der Sieger wird fair ausgelost (jede Figur gleich oft),
danach wird ein Rennverlauf mit knappem Ausgang gesucht.

Alles wird in 180x320 gezeichnet und 6-fach hochskaliert (echter Pixel-Look).
Musik und Effekte sind synthetisch erzeugt (eigene Chiptune-Melodie).

  python scripts/party/race_reel.py --out reel.mp4 [--seed 7] [--winner lumi]
"""
import argparse
import math
import os
import random
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from font import draw_text, text_width  # noqa: E402
from sprites import CHARACTERS, make_sprite  # noqa: E402

LW, LH = 180, 320          # Pixel-Leinwand
SCALE = 6                  # -> 1080x1920
FPS = 30
SR = 44100

ROAD_X0, LANE_W = 22, 34   # 4 Spuren a 34 px
ROAD_X1 = ROAD_X0 + 4 * LANE_W
LEADER_Y = 112             # Bildschirmhoehe des Fuehrenden
TRACK_LEN = 1950
SIM_DT = 1 / 120

INK = (20, 16, 32)
NIGHT = (24, 20, 48)
GOLD = (255, 214, 64)
POINTS = [3, 2, 1, 0]
ORDINAL = ["1ST", "2ND", "3RD", "4TH"]


# ---------------------------------------------------------------- Simulation
def make_course(rng):
    course = []
    for lane in range(4):
        items = []
        for k in range(4):
            items.append(("oil", 380 + k * 440 + rng.uniform(-90, 90)))
        for k in range(2):
            items.append(("boost", 600 + k * 800 + rng.uniform(-120, 120)))
        course.append(sorted(items, key=lambda it: it[1]))
    return course


TRAITS = {  # (Grundtempo, Dreh-Chance auf Oel, Boost-Staerke)
    "lumi": (186, 0.45, 1.55),
    "nyx": (184, 0.30, 1.50),
    "sol": (188, 0.55, 1.70),
    "rex": (192, 0.70, 1.55),
}


def simulate(seed):
    rng = random.Random(seed)
    course = make_course(rng)
    cars = []
    for i, c in enumerate(CHARACTERS):
        base, spin, boost = TRAITS[c["key"]]
        cars.append({"p": 0.0, "v": 0.0, "base": base, "spin_p": spin, "boost_f": boost,
                     "wander": 0.0, "spin": 0.0, "boost": 0.0, "angle": 0.0, "done": None,
                     "used": set(), "lane": i})
    frames, events, t = [], [], 0.0
    leader_hist = []
    while True:
        p_max = max(c["p"] for c in cars)
        for i, car in enumerate(cars):
            if car["done"] is not None:
                car["p"] += car["v"] * SIM_DT * 0.6
                car["v"] *= 0.995
                continue
            car["wander"] += (-car["wander"] * 0.8 + rng.gauss(0, 30)) * SIM_DT
            target = car["base"] + car["wander"] + min(55, (p_max - car["p"]) * 0.22)  # Windschatten
            if car["boost"] > 0:
                target *= car["boost_f"]
                car["boost"] -= SIM_DT
            if car["spin"] > 0:
                car["spin"] -= SIM_DT
                car["angle"] += 900 * SIM_DT
                target = 25
            else:
                car["angle"] = 0.0
            car["v"] += (target - car["v"]) * min(1.0, 2.4 * SIM_DT)
            car["p"] += car["v"] * SIM_DT
            for idx, (kind, pos) in enumerate(course[i]):
                if idx in car["used"] or not (pos - 6 <= car["p"] <= pos + 6):
                    continue
                car["used"].add(idx)
                if kind == "oil" and rng.random() < car["spin_p"]:
                    car["spin"] = 0.75
                    events.append((t, "spin", i))
                elif kind == "boost":
                    car["boost"] = 0.9
                    events.append((t, "boost", i))
            if car["p"] >= TRACK_LEN:
                car["done"] = t
                events.append((t, "finish", i))
        leader_hist.append(max(range(4), key=lambda k: cars[k]["p"]))
        frames.append([(c["p"], c["angle"], c["boost"] > 0, c["spin"] > 0) for c in cars])
        t += SIM_DT
        if all(c["done"] is not None for c in cars) or t > 40:
            break
    order = sorted(range(4), key=lambda k: cars[k]["done"] if cars[k]["done"] is not None else 99)
    times = [cars[k]["done"] for k in order]
    changes = sum(1 for a, b in zip(leader_hist, leader_hist[1:]) if a != b)
    return {"course": course, "frames": frames, "events": events, "order": order, "times": times,
            "lead_changes": changes, "seed": seed}


def find_race(winner_idx, start_seed=0, tries=4000):
    best = None
    for seed in range(start_seed, start_seed + tries):
        r = simulate(seed)
        if r["order"][0] != winner_idx:
            continue
        margin = r["times"][1] - r["times"][0]
        if 0.03 < margin < 0.18 and r["lead_changes"] >= 3 and r["times"][3] - r["times"][0] < 2.5:
            return r
        if best is None or margin < best["times"][1] - best["times"][0]:
            best = r
    return best


# ---------------------------------------------------------------- Zeichnen
def _outline_any(img, color=INK):
    a = np.array(img)
    alpha = a[:, :, 3] > 0
    grow = np.zeros_like(alpha)
    grow[1:, :] |= alpha[:-1, :]
    grow[:-1, :] |= alpha[1:, :]
    grow[:, 1:] |= alpha[:, :-1]
    grow[:, :-1] |= alpha[:, 1:]
    edge = grow & ~alpha
    a[edge] = list(color) + [255]
    return Image.fromarray(a)


def make_car(color, light):
    img = Image.new("RGBA", (14, 22), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in (4, 14):  # Raeder
        d.rectangle([1, y, 2, y + 4], fill=(30, 30, 36))
        d.rectangle([11, y, 12, y + 4], fill=(30, 30, 36))
    d.rounded_rectangle([3, 1, 10, 20], radius=2, fill=color)
    d.rectangle([4, 5, 9, 7], fill=(170, 230, 255))   # Frontscheibe
    d.rectangle([4, 8, 9, 13], fill=light)            # Dach
    d.rectangle([4, 15, 9, 16], fill=(120, 170, 200))  # Heckscheibe
    d.line([(6, 1), (6, 20)], fill=(255, 255, 255))   # Rennstreifen
    d.point([(4, 1), (9, 1)], fill=(255, 250, 200))   # Scheinwerfer
    d.point([(4, 20), (9, 20)], fill=(255, 60, 60))
    return _outline_any(img)


def _stars(rng, n=40):
    return [(rng.randrange(LW), rng.randrange(LH), rng.choice([1, 1, 2])) for _ in range(n)]


class Painter:
    def __init__(self, race, seed):
        self.race = race
        rng = random.Random(seed)
        self.stars = _stars(rng)
        self.cars = [make_car(c["color"], c["light"]) for c in CHARACTERS]
        self.trees = [(rng.choice([rng.uniform(2, 16), rng.uniform(162, 176)]), rng.uniform(-400, TRACK_LEN + 600))
                      for _ in range(70)]
        self.sprites = {}

    def sprite(self, key, pose, frame, scale):
        k = (key, pose, frame, scale)
        if k not in self.sprites:
            s = make_sprite(key, pose, frame)
            self.sprites[k] = s.resize((s.width * scale, s.height * scale), Image.NEAREST)
        return self.sprites[k]

    # --- Hintergrund-Sterne
    def night(self, img, t):
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, LW, LH], fill=NIGHT)
        for i, (x, y, s) in enumerate(self.stars):
            if (int(t * 4) + i) % 7:
                d.rectangle([x, y, x + s - 1, y + s - 1], fill=(200, 200, 255) if s == 1 else (255, 240, 180))

    # --- Strecke
    def track(self, img, cam, state):
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, LW, LH], fill=(64, 150, 72))
        off = int(cam) % 8
        for y in range(-8, LH + 8, 8):  # Gras-Muster
            for x in range(0, LW, 8):
                if ((x // 8) + ((y + off) // 8)) % 2 == 0:
                    d.rectangle([x, y + off, x + 3, y + off + 3], fill=(56, 136, 64))
        for tx, ty in self.trees:
            sy = LEADER_Y - (ty - cam)
            if -12 < sy < LH + 12:
                d.ellipse([tx - 5, sy - 5, tx + 5, sy + 5], fill=(30, 96, 48))
                d.ellipse([tx - 4, sy - 5, tx + 2, sy + 1], fill=(48, 124, 60))
        d.rectangle([ROAD_X0, 0, ROAD_X1 - 1, LH], fill=(58, 58, 70))
        coff = int(cam) % 12
        for y in range(-12, LH + 12, 12):  # Randsteine
            col = (230, 50, 60) if ((y + coff) // 12) % 2 else (240, 240, 240)
            d.rectangle([ROAD_X0 - 4, y + coff, ROAD_X0 - 1, y + coff + 5], fill=col)
            d.rectangle([ROAD_X1, y + coff, ROAD_X1 + 3, y + coff + 5], fill=col)
        loff = int(cam) % 16
        for lane in range(1, 4):  # Spurlinien
            x = ROAD_X0 + lane * LANE_W
            for y in range(-16, LH + 16, 16):
                d.rectangle([x, y + loff, x, y + loff + 7], fill=(200, 200, 210))
        for wy, kind in ((0, "start"), (TRACK_LEN, "finish")):
            sy = int(LEADER_Y - (wy - cam))
            if -10 < sy < LH + 10:
                for x in range(ROAD_X0, ROAD_X1, 4):
                    for r in range(2):
                        col = (245, 245, 245) if ((x // 4) + r) % 2 == 0 else (20, 20, 24)
                        if kind == "start":
                            col = (245, 245, 245)
                        d.rectangle([x, sy + r * 4 - 4, x + 3, sy + r * 4 - 1], fill=col)
        for lane, items in enumerate(self.race["course"]):
            cx = ROAD_X0 + lane * LANE_W + LANE_W // 2
            for kind, pos in items:
                sy = int(LEADER_Y - (pos - cam))
                if not -10 < sy < LH + 10:
                    continue
                if kind == "oil":
                    d.ellipse([cx - 7, sy - 4, cx + 7, sy + 4], fill=(18, 14, 24))
                    d.point([(cx - 3, sy - 2), (cx + 2, sy - 1)], fill=(120, 90, 200))
                else:
                    d.rectangle([cx - 7, sy - 6, cx + 7, sy + 6], fill=(255, 200, 40))
                    for k in (-3, 2):
                        d.line([(cx - 4, sy + k + 3), (cx, sy + k), (cx + 4, sy + k + 3)], fill=(230, 90, 20))
        for i, (p, angle, boosting, spinning) in enumerate(state):
            cx = ROAD_X0 + i * LANE_W + LANE_W // 2
            sy = LEADER_Y - (p - cam)
            sy = min(sy, LH - 30)
            car = self.cars[i]
            if angle:
                car = car.rotate(-angle % 360, resample=Image.NEAREST, expand=True)
            if boosting:
                fy = int(sy + 11)
                d.polygon([(cx - 3, fy), (cx + 3, fy), (cx, fy + 6 + (int(cam) % 3))], fill=(255, 150, 30))
                d.polygon([(cx - 1, fy), (cx + 1, fy), (cx, fy + 3)], fill=(255, 245, 160))
            img.alpha_composite(car, (int(cx - car.width / 2), int(sy - car.height / 2)))
            draw_text(img, (cx, int(sy) - 19), f"P{i + 1}", CHARACTERS[i]["color"], center=True, shadow=INK)
            if spinning:
                draw_text(img, (cx, int(sy) + 13), "!!", (255, 255, 255), center=True, shadow=INK)

    def hud(self, img, state, ranks, title="NEON RALLY"):
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, LW, 30], fill=INK)
        for i, c in enumerate(CHARACTERS):
            x = 2 + i * 44
            d.rectangle([x, 3, x + 41, 26], fill=c["color"])
            d.rectangle([x + 1, 4, x + 40, 25], fill=INK)
            draw_text(img, (x + 3, 6), f"P{i + 1}", c["color"])
            draw_text(img, (x + 3, 16), c["name"], (255, 255, 255))
            if ranks:
                draw_text(img, (x + 21, 6), ORDINAL[ranks[i]][:1], GOLD if ranks[i] == 0 else (180, 180, 200))
        d.rectangle([0, LH - 16, LW, LH], fill=INK)
        draw_text(img, (LW // 2, LH - 12), title, GOLD, center=True)


def ranks_of(state):
    order = sorted(range(4), key=lambda k: -state[k][0])
    r = [0] * 4
    for pos, k in enumerate(order):
        r[k] = pos
    return r


# ---------------------------------------------------------------- Ton
def _tone(freq, dur, vol=0.2, duty=0.5, decay=6.0):
    n = int(SR * dur)
    t = np.arange(n) / SR
    wave_ = np.where((t * freq) % 1 < duty, 1.0, -1.0)
    return wave_ * vol * np.exp(-t * decay)


def _noise(dur, vol=0.15, decay=20.0, seed=0):
    n = int(SR * dur)
    t = np.arange(n) / SR
    return np.random.default_rng(seed).uniform(-1, 1, n) * vol * np.exp(-t * decay)


def _note(name):
    names = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    semis = names[name[0]] + (1 if "#" in name else 0) + 12 * (int(name[-1]) - 4)
    return 261.63 * 2 ** (semis / 12)


def _add(buf, start, sig):
    i = int(start * SR)
    if i >= len(buf):
        return
    sig = sig[: len(buf) - i]
    buf[i:i + len(sig)] += sig


MELODY = ["E5", "G5", "A5", "G5", "E5", "D5", "C5", "D5", "E5", "G5", "C6", "B5", "A5", "G5", "E5", "G5"]
BASS = ["C3", "C3", "A2", "A2", "F2", "F2", "G2", "G2"]
INTRO_ARP = ["C5", "E5", "G5", "E5", "A4", "C5", "E5", "C5"]


def build_audio(total, marks, events):
    buf = np.zeros(int(SR * total) + SR)
    step = 60 / 150 / 2  # Achtel bei 150 BPM
    t = 0.0
    k = 0
    while t < marks["countdown"]:  # Intro: ruhiges Arpeggio + Ticken
        _add(buf, t, _tone(_note(INTRO_ARP[k % 8]), step * 0.9, 0.07, 0.25, 5))
        if k % 2 == 0:
            _add(buf, t, _noise(0.03, 0.05, 60, k))
        t += step
        k += 1
    for n in range(3):  # 3-2-1
        _add(buf, marks["countdown"] + n * 0.7, _tone(440, 0.25, 0.22, 0.5, 4))
    _add(buf, marks["go"], _tone(880, 0.5, 0.25, 0.5, 3))
    t, k = marks["go"], 0
    while t < marks["result"]:  # Rennen: Melodie, Bass, Drums
        _add(buf, t, _tone(_note(MELODY[k % 16]), step * 0.85, 0.09, 0.25, 4))
        if k % 2 == 0:
            _add(buf, t, _tone(_note(BASS[(k // 2) % 8]), step * 1.8, 0.12, 0.5, 2))
            _add(buf, t, _noise(0.06, 0.12 if k % 4 == 0 else 0.06, 30, k))
        else:
            _add(buf, t, _noise(0.02, 0.04, 80, k))
        t += step
        k += 1
    for et, kind, _i in events:
        if kind == "boost":
            n = int(SR * 0.35)
            tt = np.arange(n) / SR
            f = 300 + 1400 * tt / 0.35
            _add(buf, et, np.where((np.cumsum(f) / SR) % 1 < 0.5, 1, -1) * 0.07 * np.exp(-tt * 4))
        elif kind == "spin":
            _add(buf, et, _noise(0.45, 0.14, 6, int(et * 100)))
    fan = ["C5", "E5", "G5", "C6", "G5", "C6"]
    for n, name in enumerate(fan):  # Sieger-Fanfare
        _add(buf, marks["result"] + n * 0.13, _tone(_note(name), 0.3 if n < 5 else 0.9, 0.16, 0.5, 2.5))
    t, k = marks["result"] + 1.2, 0
    while t < total:
        _add(buf, t, _tone(_note(INTRO_ARP[k % 8]), step * 0.9, 0.05, 0.25, 5))
        t += step
        k += 1
    fade = int(SR * 0.6)
    end = int(SR * total)
    buf[end - fade:end] *= np.linspace(1, 0, fade)
    buf = buf[:end]
    buf /= max(1.0, np.abs(buf).max() / 0.9)
    return (buf * 32767).astype(np.int16)


# ---------------------------------------------------------------- Szenen
def scene_intro(p, img, t, dur, race_no):
    p.night(img, t)
    draw_text(img, (LW // 2, 10), f"PARTY CUP - RACE {race_no:02d}", (180, 180, 220), center=True)
    pulse = GOLD if int(t * 3) % 2 == 0 else (255, 255, 255)
    draw_text(img, (LW // 2, 26), "WHO WINS?", pulse, scale=3, center=True, shadow=INK)
    d = ImageDraw.Draw(img)
    for i, c in enumerate(CHARACTERS):
        col, row = i % 2, i // 2
        x0, y0 = 10 + col * 84, 62 + row * 104
        appear = max(0.0, min(1.0, (t - 0.15 * i) / 0.25))
        if appear <= 0:
            continue
        d.rectangle([x0, y0, x0 + 75, y0 + 96], fill=c["color"])
        d.rectangle([x0 + 2, y0 + 2, x0 + 73, y0 + 94], fill=INK)
        d.rectangle([x0 + 2, y0 + 2, x0 + 16, y0 + 14], fill=c["color"])
        draw_text(img, (x0 + 4, y0 + 5), str(c["player"]), INK)
        spr = p.sprite(c["key"], "idle", int(t * 3 + i) % 2, 2)
        drop = int((1 - appear) * 40)
        img.alpha_composite(spr, (x0 + 14, y0 + 10 - drop))
        draw_text(img, (x0 + 38, y0 + 74), c["name"], c["color"], scale=1, center=True)
        draw_text(img, (x0 + 38, y0 + 84), c["trait"], (170, 170, 200), center=True)
    left = max(0.0, 1 - max(0.0, t - 1.0) / (dur - 1.2))
    draw_text(img, (LW // 2, 278), "COMMENT 1 2 3 OR 4", (255, 255, 255), center=True)
    d.rectangle([20, 292, 160, 298], fill=(60, 56, 90))
    d.rectangle([20, 292, 20 + int(140 * left), 298], fill=GOLD)


def scene_title(p, img, t):
    p.night(img, t)
    draw_text(img, (LW // 2, 120), "GAME 1", (180, 180, 220), scale=2, center=True)
    draw_text(img, (LW // 2, 145), "NEON", GOLD, scale=4, center=True, shadow=INK)
    draw_text(img, (LW // 2, 180), "RALLY", (255, 105, 180), scale=4, center=True, shadow=INK)
    draw_text(img, (LW // 2, 225), "DODGE OIL - HIT BOOSTS", (200, 200, 230), center=True)


def render(race, out_path, race_no=1, seed=0):
    p = Painter(race, seed)
    sim_frames = race["frames"]
    intro, title, countdown = 4.4, 1.0, 2.2
    marks = {"countdown": intro + title, "go": intro + title + countdown - 0.1}
    # Rennzeit -> Videozeit, mit Zeitlupe kurz vor dem Ziel
    slow_from = race["times"][0] - 0.6
    timeline, vt, st = [], 0.0, 0.0
    t_end = race["times"][1] + 0.8
    while st < t_end:
        timeline.append(st)
        rate = 0.35 if slow_from <= st <= race["times"][0] + 0.25 else 1.0
        st += rate / FPS
        vt += 1 / FPS
    race_dur = len(timeline) / FPS
    marks["result"] = marks["go"] + race_dur
    result_dur = 4.4
    total = marks["result"] + result_dur
    win_idx = race["order"][0]
    winner = CHARACTERS[win_idx]

    events_video = []
    for et, kind, i in race["events"]:
        vt_ = next((n / FPS for n, s in enumerate(timeline) if s >= et), None)
        if vt_ is not None:
            events_video.append((marks["go"] + vt_, kind, i))
    audio = build_audio(total, marks, events_video)
    tmp = tempfile.mkdtemp()
    wav_path = os.path.join(tmp, "a.wav")
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(audio.tobytes())

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{LW * SCALE}x{LH * SCALE}", "-r", str(FPS), "-i", "-", "-i", wav_path,
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n_frames = int(total * FPS)
    start_state = [(0.0, 0.0, False, False)] * 4
    finish_flash = None
    for f in range(n_frames):
        t = f / FPS
        img = Image.new("RGBA", (LW, LH), NIGHT + (255,))
        if t < intro:
            scene_intro(p, img, t, intro, race_no)
        elif t < intro + title:
            scene_title(p, img, t)
        elif t < marks["go"]:
            ct = t - marks["countdown"]
            p.track(img, -60 + ct * 25, start_state)
            p.hud(img, start_state, None)
            n = 3 - int(ct / 0.7)
            label = str(n) if n > 0 else "GO!"
            draw_text(img, (LW // 2, 150), label, GOLD if n > 0 else (90, 255, 120), scale=6, center=True,
                      shadow=INK)
        elif t < marks["result"]:
            k = min(len(timeline) - 1, int((t - marks["go"]) * FPS))
            st = timeline[k]
            state = sim_frames[min(len(sim_frames) - 1, int(st / SIM_DT))]
            cam = max(s[0] for s in state)
            cam = min(cam, TRACK_LEN + 40)
            p.track(img, cam, state)
            p.hud(img, state, ranks_of(state))
            if st < 0.4:
                draw_text(img, (LW // 2, 150), "GO!", (90, 255, 120), scale=6, center=True, shadow=INK)
            if slow_from <= st <= race["times"][0] + 0.25 and int(t * 4) % 2 == 0:
                draw_text(img, (LW // 2, 40), "PHOTO FINISH", (255, 255, 255), center=True, shadow=INK)
            if st >= race["times"][0]:
                finish_flash = finish_flash or t
                draw_text(img, (LW // 2, 150), "FINISH!", GOLD, scale=4, center=True, shadow=INK)
        else:
            rt = t - marks["result"]
            p.night(img, t)
            d = ImageDraw.Draw(img)
            rng = random.Random(int(t * FPS))
            for _ in range(30):  # Konfetti
                x, y = rng.randrange(LW), rng.randrange(LH)
                d.rectangle([x, y, x + 1, y + 1], fill=rng.choice([c["color"] for c in CHARACTERS] + [GOLD]))
            draw_text(img, (LW // 2, 14), "WINNER", (200, 200, 230), scale=2, center=True)
            spr = p.sprite(winner["key"], "win", int(rt * 4) % 2, 4)
            hop = int(abs(math.sin(rt * 6)) * 8)
            img.alpha_composite(spr, (LW // 2 - spr.width // 2, 36 - hop))
            draw_text(img, (LW // 2, 160), f"{winner['name']} WINS!", winner["color"], scale=3, center=True,
                      shadow=INK)
            for pos, idx in enumerate(race["order"]):
                c = CHARACTERS[idx]
                y = 196 + pos * 26
                if rt < 0.5 + pos * 0.25:
                    continue
                d.rectangle([14, y, 166, y + 22], fill=INK)
                d.rectangle([14, y, 17, y + 22], fill=c["color"])
                pose = "win" if pos == 0 else ("lose" if pos == 3 else "idle")
                face = p.sprite(c["key"], pose, 0, 1)
                img.alpha_composite(face.crop((0, 0, 24, 18)), (22, y + 2))
                draw_text(img, (50, y + 4), ORDINAL[pos], GOLD if pos == 0 else (200, 200, 220))
                draw_text(img, (50, y + 13), c["name"], c["color"])
                draw_text(img, (140, y + 8), f"+{POINTS[pos]}", (255, 255, 255))
            draw_text(img, (LW // 2, 302), "WHO WINS NEXT? FOLLOW", (200, 200, 230), center=True)
        frame = img.convert("RGB").resize((LW * SCALE, LH * SCALE), Image.NEAREST)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    return {"winner": winner["name"], "order": [CHARACTERS[i]["name"] for i in race["order"]],
            "margin": round(race["times"][1] - race["times"][0], 3), "seconds": round(total, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--winner", choices=[c["key"] for c in CHARACTERS])
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--race-no", type=int, default=1)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    win_idx = ([c["key"] for c in CHARACTERS].index(args.winner) if args.winner
               else rng.randrange(4))  # fair: jede Figur gleich wahrscheinlich
    race = find_race(win_idx, start_seed=rng.randrange(100000))
    info = render(race, args.out, args.race_no, seed=race["seed"])
    print(info)


if __name__ == "__main__":
    main()
