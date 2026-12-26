# ruff: noqa: E501
"""QUAD PONG: Pong mit vier Seiten. Jeder verteidigt seine Wand, 3 Leben, der Letzte gewinnt.

Die Schlaeger werden von Bots gesteuert (alle mit denselben Faehigkeiten): Sie berechnen,
wo der Ball ankommt, reagieren mit kurzer Verzoegerung und kleinen Fehlern und zielen mit
der Schlaegerkante auf die Gegner. Mit der Zeit kommen mehr Baelle und alles wird schneller.
"""
import math
import os
import random
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from partykit import (  # noqa: E402
    CHARACTERS,
    FIELD_H,
    FIELD_Y0,
    FPS,
    GOLD,
    GREY,
    INK,
    WHITE,
    SimResult,
    darken,
    draw_text,
    lighten,
)

SIZE = 172
AX0 = (180 - SIZE) // 2
AY0 = FIELD_Y0 + (FIELD_H - SIZE) // 2
AX1, AY1 = AX0 + SIZE, AY0 + SIZE
CORNER = 16
PAD_LEN, PAD_T = 32, 4
LIVES = 3
SUB = 4
DT = 1 / (FPS * SUB)
PAD_SPEED = 165.0
BALL_R = 2.0
# Seite -> Spieler: 0 unten (P1), 1 oben (P2), 2 links (P3), 3 rechts (P4)
SIDES = ["bottom", "top", "left", "right"]


class QuadPong:
    NO = 4
    NAME = "QUAD PONG"
    SONG = "quadpong"   # platform/public/music/quadpong.mp3 (gleiche Musik wie online)
    RULE = "3 MISSES AND YOU'RE OUT"
    MUSIC = {"bpm": 150,
             "bass": ["A2", None, "A2", "E3", "G2", None, "G2", "D3", "F2", None, "F2", "C3", "E2", "E2", "G#2", "B2"],
             "lead": ["A4", "C5", "E5", "A5", "G5", "E5", "D5", "E5", None, "C5", "D5", "E5", "G5", None, "E5", "D5",
                      "F5", "E5", "D5", "C5", "D5", None, "B4", "C5", "E5", None, "G#4", "B4", "E5", "D5", "C5", "B4"]}

    # ------------------------------------------------------------ Simulation
    def simulate(self, seed):
        rng = random.Random(seed)
        pads = [SIZE / 2] * 4                 # Position entlang der Seite (0..SIZE)
        target = [SIZE / 2] * 4
        aim = [0.0] * 4
        aimoff = {}
        think = [0] * 4
        lives = [LIVES] * 4
        alive = [True] * 4
        balls = []                            # dict(x, y, vx, vy, owner, trail)
        pending = [int(0.3 * FPS)]            # Frames bis zum naechsten Ball
        states, events, out_order = [], [], []
        last_miss = None
        flash = [0] * 4
        f = 0
        max_f = int(70 * FPS)

        def spawn():
            alive_idx = [i for i in range(4) if alive[i]]
            to = rng.choice(alive_idx)
            ang = rng.uniform(-0.6, 0.6)
            base = {0: math.pi / 2, 1: -math.pi / 2, 2: math.pi, 3: 0.0}[to]
            sp = speed_floor()
            balls.append({"x": AX0 + SIZE / 2, "y": AY0 + SIZE / 2, "vx": math.cos(base + ang) * sp,
                          "vy": math.sin(base + ang) * sp, "owner": None, "trail": [], "age": 0})
            events.append((f, None, None, "power"))

        def speed_floor():
            return 95 + f / FPS * 3.2

        def want_balls():
            n_alive = sum(alive)
            n = 1 + (f > 7 * FPS) + (f > 19 * FPS)
            return min(n, max(1, n_alive - 1)) if n_alive > 2 else (1 + (f > 30 * FPS))

        while f < max_f:
            # Baelle nachliefern
            if len(balls) + len(pending) < want_balls():
                pending.append(int(0.9 * FPS))
            pending = [p - 1 for p in pending]
            while pending and pending[0] <= 0:
                pending.pop(0)
                spawn()

            # Bots denken (mit Reaktionszeit)
            for i in range(4):
                if not alive[i]:
                    continue
                think[i] -= 1
                if think[i] > 0:
                    continue
                think[i] = rng.randint(3, 6)
                best = None
                for b in balls:
                    eta, pos = self._predict(b, i)
                    if eta is not None and (best is None or eta < best[0]):
                        best = (eta, pos, b)
                if best:
                    eta, pos, b = best
                    spd = math.hypot(b["vx"], b["vy"])
                    err = rng.gauss(0, 3 + spd * 0.018 + eta * 9)
                    if id(b) != aim[i]:
                        aim[i] = id(b)
                        aimoff[i] = rng.uniform(-0.75, 0.75)
                    off = aimoff.get(i, 0) * PAD_LEN / 2
                    target[i] = pos - off + err
                else:
                    target[i] = SIZE / 2 + rng.uniform(-10, 10)

            for _ in range(SUB):
                for i in range(4):
                    if alive[i]:
                        lo, hi = CORNER + PAD_LEN / 2 - 2, SIZE - CORNER - PAD_LEN / 2 + 2
                        tgt = min(hi, max(lo, target[i]))
                        dpos = tgt - pads[i]
                        pads[i] += max(-PAD_SPEED * DT, min(PAD_SPEED * DT, dpos))
                for b in list(balls):
                    b["x"] += b["vx"] * DT
                    b["y"] += b["vy"] * DT
                    res = self._collide(b, pads, alive, rng)
                    if res is None:
                        continue
                    kind, side, extra = res
                    if kind == "wall":
                        events.append((f, None, None, "wall"))
                    elif kind == "corner":
                        events.append((f, None, None, "wall"))
                    elif kind == "hit":
                        b["owner"] = side
                        events.append((f, None, None, "hit"))
                        if abs(extra) > 0.8 and rng.random() < 0.5:
                            events.append((f, side, "cheer", None))
                    elif kind == "miss":
                        balls.remove(b)
                        lives[side] -= 1
                        flash[side] = 10
                        last_miss = f
                        owner = b["owner"]
                        if lives[side] <= 0:
                            alive[side] = False
                            out_order.append(side)
                            events.append((f, side, "out", "out"))
                        else:
                            events.append((f, side, "bad", "crash"))
                        if owner is not None and owner != side and alive[owner]:
                            events.append((f + 2, owner, "smug", None))
                        if sum(alive) == 1:
                            break
                if sum(alive) == 1:
                    break
            for b in balls:
                b["trail"] = ([(b["x"], b["y"])] + b["trail"])[:6]
                b["age"] += 1
            flash = [max(0, v - 1) for v in flash]
            states.append({"pads": list(pads), "lives": list(lives), "alive": list(alive),
                           "balls": [(b["x"], b["y"], b["owner"], list(b["trail"])) for b in balls],
                           "flash": list(flash), "t": f / FPS})
            f += 1
            if sum(alive) == 1:
                break
        if sum(alive) != 1:
            # Zeitlimit: wer mehr Leben hat, kommt weiter (sollte selten sein)
            rest = sorted([i for i in range(4) if alive[i]], key=lambda i: (lives[i], rng.random()))
            out_order += rest[:-1]
            for i in rest[:-1]:
                alive[i] = False
        winner = [i for i in range(4) if alive[i]][0]
        ranking = [winner] + out_order[::-1]
        stats = []
        for i in range(4):
            stats.append(f"{lives[i]} \u2665 LEFT" if i == winner else "OUT")
        # Ausscheide-Zeit fuer Statistik
        outs = {e[1]: e[0] for e in events if e[2] == "out"}
        for i in range(4):
            if i in outs:
                s = outs[i] / FPS
                stats[i] = f"OUT {int(s // 60)}:{int(s % 60):02d}"
        slow = (max(0, last_miss - int(0.9 * FPS)), last_miss + 3) if last_miss else None
        return SimResult(states, events, ranking, stats, slow=slow, finish_text="KO!",
                         meta={"out_frames": outs})

    def _predict(self, b, side):
        """Zeit bis zur Seite und Treffpunkt (entlang der Seite), mit Spiegelung an Nachbarwaenden."""
        x, y, vx, vy = b["x"] - AX0, b["y"] - AY0, b["vx"], b["vy"]
        if side == 0 and vy > 0:
            eta, along, v = (SIZE - y) / vy, x, vx
        elif side == 1 and vy < 0:
            eta, along, v = y / -vy, x, vx
        elif side == 2 and vx < 0:
            eta, along, v = x / -vx, y, vy
        elif side == 3 and vx > 0:
            eta, along, v = (SIZE - x) / vx, y, vy
        else:
            return None, None
        p = along + v * eta
        p = p % (2 * SIZE)
        if p > SIZE:
            p = 2 * SIZE - p
        return eta, p

    def _collide(self, b, pads, alive, rng):
        x, y = b["x"] - AX0, b["y"] - AY0
        r = BALL_R
        # Ecken (45-Grad-Waende)
        for cx, cy, nx, ny in ((0, 0, 1, 1), (SIZE, 0, -1, 1), (0, SIZE, 1, -1), (SIZE, SIZE, -1, -1)):
            dist = ((x - cx) * nx + (y - cy) * ny) / math.sqrt(2)
            if dist < CORNER / math.sqrt(2) + r - 1:
                n = (nx / math.sqrt(2), ny / math.sqrt(2))
                dot = b["vx"] * n[0] + b["vy"] * n[1]
                if dot < 0:
                    b["vx"] -= 2 * dot * n[0]
                    b["vy"] -= 2 * dot * n[1]
                    return ("corner", None, 0)
        checks = ((0, y > SIZE - PAD_T - r, x, b["vy"] > 0), (1, y < PAD_T + r, x, b["vy"] < 0),
                  (2, x < PAD_T + r, y, b["vx"] < 0), (3, x > SIZE - PAD_T - r, y, b["vx"] > 0))
        for side, crossed, along, moving in checks:
            if not (crossed and moving):
                continue
            if not alive[side]:
                if side < 2:
                    b["vy"] = -b["vy"]
                else:
                    b["vx"] = -b["vx"]
                return ("wall", side, 0)
            off = (along - pads[side]) / (PAD_LEN / 2 + r)
            if abs(off) <= 1.0:
                sp = min(270.0, max(math.hypot(b["vx"], b["vy"]) * 1.045, 95))
                ang = off * 1.0 + rng.uniform(-0.05, 0.05)
                if side == 0:
                    b["vx"], b["vy"] = math.sin(ang) * sp, -math.cos(ang) * sp
                elif side == 1:
                    b["vx"], b["vy"] = math.sin(ang) * sp, math.cos(ang) * sp
                elif side == 2:
                    b["vx"], b["vy"] = math.cos(ang) * sp, math.sin(ang) * sp
                else:
                    b["vx"], b["vy"] = -math.cos(ang) * sp, math.sin(ang) * sp
                return ("hit", side, off)
            # vorbei: erst werten, wenn der Ball wirklich hinter der Linie ist
            beyond = {0: y > SIZE + r, 1: y < -r, 2: x < -r, 3: x > SIZE + r}[side]
            if beyond:
                return ("miss", side, 0)
        return None

    def exciting(self, res):
        sec = res.seconds
        outs = sorted(res.meta["out_frames"].values())
        duel = (outs[-1] - outs[-2]) / FPS if len(outs) >= 2 else 0
        min_lives_w = min(s["lives"][res.winner] for s in res.states)
        ok = 30 <= sec <= 46 and duel >= 5 and min_lives_w <= 2
        return ok, f"dauer={sec:.1f} duell={duel:.1f}s minLebenSieger={min_lives_w}"

    # ------------------------------------------------------------ Darstellung
    def alive(self, st):
        return st["alive"]

    def values(self, st):
        return ["\u2665" * st["lives"][i] if st["alive"][i] else "OUT" for i in range(4)]

    def status(self, st, f):
        return f"BALLS {len(st['balls'])}"

    def draw(self, img, st, f, t):
        d = ImageDraw.Draw(img)
        shake = 0
        if max(st["flash"]) > 6:
            shake = (f % 2) * 2 - 1
        ox = shake
        # Hintergrund-Gitter
        for gx in range(AX0, AX1 + 1, 16):
            d.line([(gx + ox, AY0), (gx + ox, AY1)], fill=(34, 28, 62))
        for gy in range(AY0, AY1 + 1, 16):
            d.line([(AX0 + ox, gy), (AX1 + ox, gy)], fill=(34, 28, 62))
        d.rectangle([AX0 + ox, AY0, AX1 + ox, AY1], outline=(70, 60, 110))
        # Mittelkreis
        cx, cy = AX0 + SIZE // 2 + ox, AY0 + SIZE // 2
        d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], outline=(52, 44, 90))
        # Waende je Seite
        for i, c in enumerate(CHARACTERS):
            col = c["color"] if st["alive"][i] else GREY
            if st["flash"][i] and (f // 2) % 2:
                col = WHITE
            dark = darken(col, 0.55)
            if i == 0:
                box = [AX0 + CORNER, AY1 + 2, AX1 - CORNER, AY1 + 4]
            elif i == 1:
                box = [AX0 + CORNER, AY0 - 4, AX1 - CORNER, AY0 - 2]
            elif i == 2:
                box = [AX0 - 4, AY0 + CORNER, AX0 - 2, AY1 - CORNER]
            else:
                box = [AX1 + 2, AY0 + CORNER, AX1 + 4, AY1 - CORNER]
            box = [box[0] + ox, box[1], box[2] + ox, box[3]]
            d.rectangle(box, fill=col if st["alive"][i] else dark)
            if not st["alive"][i]:  # tote Seite wird zur Ziegelwand
                if i < 2:
                    for bx in range(box[0], box[2], 6):
                        d.line([(bx, box[1]), (bx, box[3])], fill=INK)
                else:
                    for by in range(box[1], box[3], 6):
                        d.line([(box[0], by), (box[2], by)], fill=INK)
        # Ecken
        for (x0, y0, sx, sy) in ((AX0, AY0, 1, 1), (AX1, AY0, -1, 1), (AX0, AY1, 1, -1), (AX1, AY1, -1, -1)):
            pts = [(x0 + ox, y0), (x0 + sx * CORNER + ox, y0), (x0 + ox, y0 + sy * CORNER)]
            d.polygon(pts, fill=(70, 60, 110))
            d.line([pts[1], pts[2]], fill=(120, 110, 170))
        # Schlaeger
        for i, c in enumerate(CHARACTERS):
            if not st["alive"][i]:
                continue
            p = st["pads"][i]
            col, li = c["color"], lighten(c["color"], 0.5)
            if i == 0:
                box = [AX0 + p - PAD_LEN / 2, AY1 - PAD_T, AX0 + p + PAD_LEN / 2, AY1 - 1]
            elif i == 1:
                box = [AX0 + p - PAD_LEN / 2, AY0 + 1, AX0 + p + PAD_LEN / 2, AY0 + PAD_T]
            elif i == 2:
                box = [AX0 + 1, AY0 + p - PAD_LEN / 2, AX0 + PAD_T, AY0 + p + PAD_LEN / 2]
            else:
                box = [AX1 - PAD_T, AY0 + p - PAD_LEN / 2, AX1 - 1, AY0 + p + PAD_LEN / 2]
            box = [int(box[0]) + ox, int(box[1]), int(box[2]) + ox, int(box[3])]
            d.rectangle([box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1], fill=INK)
            d.rectangle(box, fill=col)
            if i < 2:
                d.line([(box[0], box[1]), (box[2], box[1])], fill=li)
            else:
                d.line([(box[0], box[1]), (box[0], box[3])], fill=li)
        # Spieler-Labels aussen
        for i, c in enumerate(CHARACTERS):
            col = c["color"] if st["alive"][i] else GREY
            hearts = "\u2665" * st["lives"][i] if st["alive"][i] else "OUT"
            if i == 0:
                draw_text(img, (90 + ox, AY1 + 9), f"P1 {hearts}", col, center=True)
            elif i == 1:
                draw_text(img, (90 + ox, AY0 - 14), f"P2 {hearts}", col, center=True)
            elif i == 2:
                draw_text(img, (AX0 + ox, AY0 - 14), "P3", col)
                draw_text(img, (AX0 + ox, AY1 + 9), "\u2665" * st["lives"][i] if st["alive"][i] else "X",
                          col)
            else:
                draw_text(img, (AX1 - 11 + ox, AY0 - 14), "P4", col)
                txt = "\u2665" * st["lives"][i] if st["alive"][i] else "X"
                draw_text(img, (AX1 + 1 + ox - 6 * len(txt), AY1 + 9), txt, col)
        # Baelle mit Spur
        for x, y, owner, trail in st["balls"]:
            col = CHARACTERS[owner]["color"] if owner is not None else WHITE
            for k, (tx, ty) in enumerate(trail[1:]):
                a = 1 - (k + 1) / len(trail)
                tc = tuple(int(v * a + 22 * (1 - a)) for v in col)
                d.rectangle([tx - 1 + ox, ty - 1, tx + 1 + ox, ty + 1], fill=tc)
            d.rectangle([x - 3 + ox, y - 3, x + 3 + ox, y + 3], fill=INK)
            d.rectangle([x - 2 + ox, y - 2, x + 2 + ox, y + 2], fill=lighten(col, 0.3))
            d.point((int(x) - 1 + ox, int(y) - 1), fill=WHITE)
        _ = (Image, GOLD)


if __name__ == "__main__":
    from partykit import run_cli
    run_cli(QuadPong)
