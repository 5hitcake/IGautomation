# ruff: noqa: E501
"""LAVA CLIMB: von Plattform zu Plattform nach oben springen, waehrend die Lava steigt.
Brueckelnde Plattformen brechen weg, Federn katapultieren nach oben. Wer die Lava beruehrt, ist raus.

Bots waehlen bei jedem Sprung eine erreichbare Plattform (hoeher ist besser, Federn sind toll,
Brueckelsteine riskant), springen mit kleinen Timing- und Zielfehlern und steuern in der Luft nach.
"""
import math
import os
import random
import sys

from PIL import ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from partykit import (  # noqa: E402
    CHARACTERS,
    FIELD_H,
    FIELD_Y0,
    FPS,
    GOLD,
    INK,
    WHITE,
    SimResult,
    darken,
    draw_text,
    lighten,
)

GRAV = 560.0
JUMP_V = 318.0
SPRING_V = 470.0
AIR_SPEED = 92.0
PW = 4                  # halbe Spielerbreite
WALL_L, WALL_R = 8, 172
ROW_H = 30
VIEW = FIELD_H


def make_platforms(rng, n_rows=200):
    """Plattformen: dict(x0, x1, y, kind, phase). y waechst nach oben.
    Jede Reihe hat mindestens eine Plattform, die von der Reihe darunter gut erreichbar ist."""
    plats = [{"x0": WALL_L, "x1": WALL_R, "y": 0.0, "kind": "ground", "phase": 0.0}]
    prev = [90.0]
    for row in range(1, n_rows):
        y = row * ROW_H + rng.uniform(-4, 4)
        anchor = rng.choice(prev)
        centers = [min(max(anchor + rng.uniform(-48, 48), WALL_L + 20), WALL_R - 20)]
        if rng.random() < 0.6 or row < 3:
            for _ in range(10):
                c2 = rng.uniform(WALL_L + 20, WALL_R - 20)
                if abs(c2 - centers[0]) > 50:
                    centers.append(c2)
                    break
        for k, cx in enumerate(centers):
            w = rng.randint(24, 36)
            kind = rng.choices(["stone", "crumble", "spring", "move"], [0.58, 0.2, 0.08, 0.14])[0]
            if row < 3 or (k == 0 and kind == "crumble" and rng.random() < 0.5):
                kind = "stone"
            plats.append({"x0": cx - w / 2, "x1": cx + w / 2, "y": y, "kind": kind, "phase": rng.uniform(0, 6.28)})
        prev = centers
    return plats


def plat_x(p, t):
    if p["kind"] != "move":
        return p["x0"], p["x1"]
    off = math.sin(t * 1.4 + p["phase"]) * 16
    x0, x1 = p["x0"] + off, p["x1"] + off
    if x0 < WALL_L:
        x1 += WALL_L - x0
        x0 = WALL_L
    if x1 > WALL_R:
        x0 -= x1 - WALL_R
        x1 = WALL_R
    return x0, x1


class Jumper:
    def __init__(self, i):
        self.i = i
        self.x = 30 + i * 40
        self.y = 0.0
        self.vx = self.vy = 0.0
        self.on = 0          # Index der Plattform oder None
        self.alive = True
        self.wait = 10 + i * 3
        self.tx = self.x
        self.target = None
        self.best = 0.0
        self.squash = 0


class LavaClimb:
    NO = 7
    NAME = "LAVA CLIMB"
    SONG = "lavaclimb"   # platform/public/music/lavaclimb.mp3 (gleiche Musik wie online)
    RULE = "CLIMB FAST - THE LAVA RISES"
    MUSIC = {"bpm": 160,
             "bass": ["A2", "A2", "C3", "A2", "D3", "A2", "C3", "B2", "A2", "A2", "C3", "A2", "E3", "D3", "C3", "B2"],
             "lead": ["A5", "E5", "A5", "C6", "B5", "A5", "G5", "E5", "F5", "C5", "F5", "A5", "G5", "F5", "E5", None,
                      "A5", "E5", "A5", "C6", "D6", "C6", "B5", "A5", "G#5", "E5", "B5", "G#5", "E6", None, "E6", None]}

    def simulate(self, seed):
        rng = random.Random(seed)
        plats = make_platforms(rng)
        broken = {}       # idx -> frame, an dem sie bricht
        players = [Jumper(i) for i in range(4)]
        lava = -40.0
        cam = -36.0
        states, events, out_order, out_frames = [], [], [], {}
        leader_prev = None
        pops = []
        f = 0
        while f < 70 * FPS and sum(p.alive for p in players) > 1:
            t = f / FPS
            lava_speed = 0 if t < 3 else (15 + t * 1.3)
            # Gummiband: weit abgeschlagene Lava holt auf
            top = max((p.y for p in players if p.alive), default=0)
            low = min((p.y for p in players if p.alive), default=0)
            if low - lava > 110:
                lava_speed *= 1.8
            if top - lava > 220:
                lava_speed *= 1.4
            lava += lava_speed / FPS
            for p in players:
                if not p.alive:
                    continue
                if p.on is not None:
                    pl = plats[p.on]
                    if p.on in broken and f >= broken[p.on]:
                        p.on = None
                        events.append((f, p.i, "bad", "fall"))
                    else:
                        x0, x1 = plat_x(pl, t)
                        if pl["kind"] == "move":
                            px0, _ = plat_x(pl, t - 1 / FPS)
                            p.x += x0 - px0
                        p.x = min(max(p.x, x0 + 1), x1 - 1)
                        p.y = pl["y"]
                        p.wait -= 1
                        if p.wait <= 0:
                            self._jump(p, plats, broken, t, f, rng, events)
                if p.on is None:
                    # Luftsteuerung zum Ziel
                    dx = p.tx - p.x
                    p.vx = max(-AIR_SPEED, min(AIR_SPEED, dx * 6))
                    p.vy -= GRAV / FPS
                    ny = p.y + p.vy / FPS
                    p.x = min(max(p.x + p.vx / FPS, WALL_L + PW), WALL_R - PW)
                    if p.vy < 0:
                        for k, pl in enumerate(plats):
                            if k in broken and f >= broken[k]:
                                continue
                            if p.y >= pl["y"] >= ny:
                                x0, x1 = plat_x(pl, t)
                                if x0 - PW + 1 <= p.x <= x1 + PW - 1:
                                    ny = pl["y"]
                                    p.on = k
                                    p.vy = 0
                                    p.squash = 4
                                    p.wait = rng.randint(4, 12)
                                    events.append((f, None, None, "drop"))
                                    if pl["kind"] == "crumble" and k not in broken:
                                        broken[k] = f + int(0.55 * FPS)
                                    if pl["kind"] == "spring":
                                        p.on = None
                                        p.vy = SPRING_V
                                        p.target = None
                                        self._air_target(p, plats, broken, t, f, rng, high=True)
                                        events.append((f, p.i, "good", "spring"))
                                    break
                    p.y = ny
                p.squash = max(0, p.squash - 1)
                if p.y > p.best + 60 and p.on is not None:
                    p.best = p.y
                if p.y <= lava + 2:
                    p.alive = False
                    out_order.append(p.i)
                    out_frames[p.i] = f
                    pops.append((f, p.x, lava))
                    events.append((f, p.i, "out", "boom"))
                elif p.y - lava < 16 and f % 12 == 0 and rng.random() < 0.4:
                    events.append((f, p.i, "bad", None))
            alive = [p for p in players if p.alive]
            leader = max(alive, key=lambda p: p.y).i if alive else None
            if leader_prev is not None and leader != leader_prev and leader is not None and f % 3 == 0:
                events.append((f, leader, "cheer", None))
            leader_prev = leader
            # Kamera
            top = max((p.y for p in alive), default=lava)
            want = min(max(top + 40 - VIEW, lava - 36), lava - 16)
            cam += (want - cam) * 0.18
            states.append({"players": [(p.x, p.y, p.vy, p.alive, p.on is None, p.squash) for p in players],
                           "lava": lava, "cam": cam, "broken": {k: v for k, v in broken.items() if f < v + int(0.8 * FPS)},
                           "gone": {k for k, v in broken.items() if f >= v}, "alive": [p.alive for p in players],
                           "pops": [pp for pp in pops if f - pp[0] < 30], "t": t,
                           "height": [int(max(0, p.y) / 10) for p in players], "plats": plats})
            f += 1
        alive_idx = [p.i for p in players if p.alive]
        draw = len(alive_idx) != 1
        if len(alive_idx) > 1:
            alive_idx.sort(key=lambda i: -players[i].y)
            out_order += alive_idx[1:][::-1]
            alive_idx = alive_idx[:1]
        winner = alive_idx[0] if alive_idx else out_order.pop()
        ranking = [winner] + out_order[::-1]
        heights = [max(s["height"][i] for s in states) for i in range(4)]
        stats = [f"{heights[i]} M" for i in range(4)]
        last = max(out_frames.values()) if out_frames else len(states) - 1
        for _ in range(int(0.7 * FPS)):
            states.append(states[-1])
        return SimResult(states, events, ranking, stats, slow=(max(0, last - 24), last + 5), finish_text="KO!",
                         meta={"out_frames": out_frames, "draw": draw, "plats": plats})

    def _candidates(self, p, plats, broken, t, f, vy0):
        """Erreichbare Plattformen fuer einen Sprung mit Startgeschwindigkeit vy0."""
        apex = vy0 * vy0 / (2 * GRAV)
        out = []
        for k, pl in enumerate(plats):
            if k == p.on or (k in broken and f >= broken[k] - 5):
                continue
            dy = pl["y"] - p.y
            if dy < -40 or dy > apex - 6:
                continue
            # Flugzeit bis zur Hoehe dy im Fall
            disc = vy0 * vy0 - 2 * GRAV * dy
            if disc < 0:
                continue
            tf = (vy0 + math.sqrt(disc)) / GRAV
            x0, x1 = plat_x(pl, t + tf)
            cx = min(max(p.x, x0 + 4), x1 - 4)
            if abs(cx - p.x) > AIR_SPEED * tf * 0.9:
                continue
            out.append((k, pl, dy, cx, tf))
        return out

    def _jump(self, p, plats, broken, t, f, rng, events):
        cands = self._candidates(p, plats, broken, t, f, JUMP_V)
        if not cands:
            p.wait = rng.randint(3, 8)
            return
        best, pick = -1e9, None
        for k, pl, dy, cx, tf in cands:
            s = dy * 1.0 + rng.uniform(0, 14)
            if pl["kind"] == "spring":
                s += 30
            if pl["kind"] == "crumble":
                s -= 8
            if pl["kind"] == "move":
                s -= 4
            s -= abs(cx - p.x) * 0.12
            if s > best:
                best, pick = s, (k, pl, cx)
        k, pl, cx = pick
        x0, x1 = plat_x(pl, t + 0.5)
        err = rng.gauss(0, 5.5)
        p.tx = min(max(cx + err, WALL_L + PW), WALL_R - PW)
        p.target = k
        p.on = None
        p.vy = JUMP_V
        events.append((f, None, None, "jump"))

    def _air_target(self, p, plats, broken, t, f, rng, high=False):
        cands = self._candidates(p, plats, broken, t, f, p.vy)
        if cands:
            k, pl, dy, cx, tf = max(cands, key=lambda c: c[2] + rng.uniform(0, 20))
            p.tx = cx + rng.gauss(0, 4)

    def exciting(self, res):
        if res.meta["draw"]:
            return False, "unentschieden"
        outs = sorted(res.meta["out_frames"].values())
        sec = res.seconds
        duel = (outs[-1] - outs[-2]) / FPS if len(outs) >= 3 else 0
        ok = 28 <= sec <= 44 and duel >= 3 and outs[0] / FPS > 8
        return ok, f"dauer={sec:.1f} duell={duel:.1f} erster={outs[0] / FPS:.1f}"

    def alive(self, st):
        return st["alive"]

    def values(self, st):
        return [f"{st['height'][i]}M" if st["alive"][i] else "OUT" for i in range(4)]

    def status(self, st, f):
        return f"LAVA {max(0, int(st['lava'] / 10))}M"

    def draw(self, img, st, f, t):
        d = ImageDraw.Draw(img)
        y_top, y_bot = FIELD_Y0, FIELD_Y0 + FIELD_H
        cam = st["cam"]

        def sy(y):
            return y_bot - (y - cam)

        for yy in range(y_top, y_bot, 2):
            k = (yy - y_top) / FIELD_H
            d.line([(0, yy), (180, yy)], fill=(int(30 + 40 * k), int(16 + 6 * k), int(46 - 10 * k)))
        # Felswaende mit Parallaxe
        for side in (0, 1):
            for k in range(-2, 12):
                wy = int(sy(math.floor(cam / 40) * 40 + k * 40))
                x = 0 if side == 0 else 180 - WALL_L
                d.rectangle([x, wy - 40, x + WALL_L - 1, wy], fill=(60, 44, 70))
                d.line([(x, wy), (x + WALL_L - 1, wy)], fill=(40, 28, 50))
                d.point((x + 3, wy - 20), fill=(90, 70, 100))
        # Hoehenmarken
        for m in range(int(cam // 100) * 100, int(cam + VIEW + 100), 100):
            yy = int(sy(m))
            if y_top < yy < y_bot - 4 and m > 0:
                draw_text(img, (WALL_L + 2, yy - 3), f"{m // 10}M", (120, 100, 140))
        plats = st["plats"]
        for k, pl in enumerate(plats):
            if k in st["gone"]:
                continue
            yy = sy(pl["y"])
            if yy < y_top - 4 or yy > y_bot + 6:
                continue
            x0, x1 = plat_x(pl, st["t"])
            shake = 0
            if k in st["broken"]:
                shake = (f % 2) * 2 - 1
            x0, x1 = int(x0) + shake, int(x1) + shake
            yy = int(yy)
            kind = pl["kind"]
            col = {"ground": (90, 80, 100), "stone": (130, 120, 150), "crumble": (150, 100, 60),
                   "spring": (130, 120, 150), "move": (80, 140, 200)}[kind]
            d.rectangle([x0, yy, x1, yy + 5], fill=INK)
            d.rectangle([x0 + 1, yy + 1, x1 - 1, yy + 4], fill=col)
            d.line([(x0 + 1, yy + 1), (x1 - 1, yy + 1)], fill=lighten(col, 0.4))
            if kind == "crumble":
                for cx in range(x0 + 4, x1 - 2, 7):
                    d.line([(cx, yy + 1), (cx + 2, yy + 4)], fill=darken(col, 0.5))
            if kind == "spring":
                mx = (x0 + x1) // 2
                d.rectangle([mx - 4, yy - 4, mx + 4, yy - 3], fill=GOLD)
                d.line([(mx - 3, yy - 2), (mx + 3, yy - 1)], fill=(200, 160, 40))
                d.line([(mx - 3, yy - 1), (mx + 3, yy)], fill=(200, 160, 40))
        for i, (x, y, vy, alive, air, squash) in enumerate(st["players"]):
            if not alive:
                continue
            c = CHARACTERS[i]
            yy = sy(y)
            if yy < y_top + 2:   # oberhalb des Bildes: Pfeil
                d.polygon([(x - 4, y_top + 9), (x + 4, y_top + 9), (x, y_top + 3)], fill=c["color"])
                draw_text(img, (int(x), y_top + 11), str(i + 1), c["color"], center=True, shadow=INK)
                continue
            if yy > y_bot - 2:
                continue
            w, h = 5, 9
            if squash:
                w, h = 7, 7
            elif air and vy > 150:
                w, h = 4, 11
            x0, y0 = int(x - w), int(yy - h)
            d.rectangle([x0 - 1, y0 - 1, int(x + w) + 1, int(yy)], fill=INK)
            d.rectangle([x0, y0, int(x + w), int(yy) - 1], fill=c["color"])
            d.line([(x0, y0), (int(x + w), y0)], fill=lighten(c["color"], 0.5))
            ey = y0 + 3
            d.rectangle([int(x) - 3, ey, int(x) - 2, ey + 1], fill=WHITE)
            d.rectangle([int(x) + 1, ey, int(x) + 2, ey + 1], fill=WHITE)
            d.point((int(x) - 2, ey + 1), fill=INK)
            d.point((int(x) + 2, ey + 1), fill=INK)
            draw_text(img, (int(x), y0 - 10), str(i + 1), c["color"], center=True, shadow=INK)
        # Lava
        ly = int(sy(st["lava"]))
        glow = max(y_top, ly - 26)
        for yy in range(glow, min(ly, y_bot)):
            if yy % 2 == 0:
                a = (yy - glow) / 26
                d.line([(0, yy), (180, yy)], fill=(int(60 + 120 * a), int(20 + 30 * a), 40))
        if ly < y_bot:
            for x in range(0, 181, 2):
                wy = ly + int(math.sin(x * 0.15 + t * 4) * 2)
                d.line([(x, wy), (x + 1, wy)], fill=(255, 200, 60))
                d.rectangle([x, wy + 1, x + 1, y_bot], fill=(240, 90, 30))
            for k in range(8):
                bx = (k * 37 + int(t * 9)) % 180
                by = ly + 6 + (k * 13 + int(t * 20)) % max(1, (y_bot - ly - 4) or 1)
                if by < y_bot:
                    d.rectangle([bx, by, bx + 2, by + 1], fill=(255, 160, 50))
        for (f0, x, lv) in st["pops"]:
            k = f - f0
            yy = sy(lv)
            for a in range(6):
                ang = a * math.pi / 3 + 0.5
                px, py = x + math.cos(ang) * k * 1.2, yy - abs(math.sin(ang)) * k * 1.5 + k * k * 0.05
                d.rectangle([px, py, px + 1, py + 1], fill=(255, 200, 80))


if __name__ == "__main__":
    from partykit import run_cli
    run_cli(LavaClimb)
