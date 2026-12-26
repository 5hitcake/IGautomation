# ruff: noqa: E501
"""SUMO ICE: vier Pucks auf einer schmelzenden Eisscholle. Schubsen, rammen (Dash), ausweichen.
Wer ins Wasser faellt, ist raus. Ein Stern macht kurz schwer und unaufhaltsam.

Bots positionieren sich zwischen Mitte und Gegner, rammen ihn nach aussen, weichen
Angriffen aus und retten sich vom Rand -- mit menschlichen Reaktionszeiten und Zielfehlern.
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

CX, CY = 90, FIELD_Y0 + FIELD_H // 2
R0, R_MIN = 84, 28
SHRINK_START, SHRINK_END = 8, 48
PR = 8
SUB = 4
DT = 1 / (FPS * SUB)
ACC = 230.0
FRICTION = 0.9         # Geschwindigkeitsverlust pro Sekunde (Anteil)
DASH = 150.0
DASH_CD = int(2.4 * FPS)
STARTS = [(math.pi / 2), (-math.pi / 2), (math.pi), (0.0)]


def radius_at(t):
    if t < SHRINK_START:
        return R0
    k = min(1.0, (t - SHRINK_START) / (SHRINK_END - SHRINK_START))
    return R0 - (R0 - R_MIN) * (k ** 0.85)


class Puck:
    def __init__(self, i):
        a = STARTS[i]
        self.i = i
        self.x, self.y = CX + math.cos(a) * 50, CY + math.sin(a) * 50
        self.vx = self.vy = 0.0
        self.ax = self.ay = 0.0
        self.alive = True
        self.cd = int(1.0 * FPS)
        self.heavy = 0
        self.think = 0
        self.dodge = 0
        self.last_hit = (None, -999)
        self.fall = None
        self.face = (0.0, 1.0)
        self.dashing = 0


class SumoIce:
    NO = 6
    NAME = "SUMO ICE"
    RULE = "PUSH THEM INTO THE WATER"
    SONG = "sumoice"   # platform/public/js/songs.json (gleiche Musik wie online)
    MUSIC = {"bpm": 128,
             "bass": ["F2", None, "F3", None, "D#2", None, "D#3", None, "C#2", None, "C#3", None, "D#2", "D#3", "G#2", "C3"],
             "lead": ["F5", None, "G#5", "C6", None, "A#5", "G#5", None, "G5", None, "A#5", "D#6", None, "C6", "A#5", None,
                      "C#6", None, "C6", "A#5", "G#5", None, "F5", None, "G5", "G#5", "A#5", "C6", "D#6", None, "C6", None]}

    def simulate(self, seed):
        rng = random.Random(seed)
        pucks = [Puck(i) for i in range(4)]
        star = None
        star_timer = int(6 * FPS)
        states, events, out_order, out_frames = [], [], [], {}
        chunks = []
        hits = [0] * 4
        f = 0
        prev_r = R0
        while f < 70 * FPS and sum(p.alive for p in pucks) > 1:
            t = f / FPS
            r = radius_at(t)
            if int(prev_r) != int(r):
                a = rng.uniform(0, 2 * math.pi)
                chunks.append((f, CX + math.cos(a) * prev_r, CY + math.sin(a) * prev_r))
                if rng.random() < 0.3:
                    events.append((f, None, None, "tick"))
            prev_r = r
            star_timer -= 1
            if star is None and star_timer <= 0:
                a, d = rng.uniform(0, 2 * math.pi), rng.uniform(0, r * 0.6)
                star = (CX + math.cos(a) * d, CY + math.sin(a) * d)
            # Bots
            for p in pucks:
                if not p.alive:
                    continue
                p.cd = max(0, p.cd - 1)
                p.heavy = max(0, p.heavy - 1)
                p.dashing = max(0, p.dashing - 1)
                p.think -= 1
                if p.think <= 0:
                    self._decide(p, pucks, r, star, rng, f, events)
            for _ in range(SUB):
                for p in pucks:
                    if not p.alive:
                        continue
                    p.vx += p.ax * DT
                    p.vy += p.ay * DT
                    damp = 1 - FRICTION * DT
                    p.vx *= damp
                    p.vy *= damp
                    sp = math.hypot(p.vx, p.vy)
                    lim = 260 if p.dashing else 120
                    if sp > lim:
                        p.vx, p.vy = p.vx / sp * lim, p.vy / sp * lim
                    p.x += p.vx * DT
                    p.y += p.vy * DT
                alive = [p for p in pucks if p.alive]
                for a_i in range(len(alive)):
                    for b_i in range(a_i + 1, len(alive)):
                        self._collide(alive[a_i], alive[b_i], f, events, hits)
            # Stern
            if star:
                for p in pucks:
                    if p.alive and math.hypot(p.x - star[0], p.y - star[1]) < PR + 4:
                        p.heavy = int(4 * FPS)
                        star = None
                        star_timer = int(rng.uniform(7, 10) * FPS)
                        events.append((f, p.i, "cheer", "power"))
                        break
            # Rand
            for p in pucks:
                if not p.alive:
                    continue
                dist = math.hypot(p.x - CX, p.y - CY)
                if dist > r + 2:
                    p.alive = False
                    p.fall = f
                    out_order.append(p.i)
                    out_frames[p.i] = f
                    events.append((f, p.i, "out", "splash"))
                    who, when = p.last_hit
                    if who is not None and f - when < 2 * FPS and pucks[who].alive:
                        events.append((f + 3, who, "good", None))
                elif dist > r - 4 and f % 10 == 0 and rng.random() < 0.3:
                    events.append((f, p.i, "bad", None))
            states.append({"pucks": [(p.x, p.y, p.vx, p.vy, p.alive, p.fall, p.heavy > 0, p.dashing > 0, p.face) for p in pucks],
                           "r": r, "star": star, "chunks": [c for c in chunks if f - c[0] < 24],
                           "alive": [p.alive for p in pucks], "cd": [p.cd for p in pucks], "t": t})
            f += 1
        alive_idx = [p.i for p in pucks if p.alive]
        draw = len(alive_idx) != 1
        if len(alive_idx) > 1:
            alive_idx.sort(key=lambda i: math.hypot(pucks[i].x - CX, pucks[i].y - CY))
            out_order += alive_idx[1:][::-1]
            alive_idx = alive_idx[:1]
        winner = alive_idx[0] if alive_idx else out_order.pop()
        ranking = [winner] + out_order[::-1]
        stats = [f"{hits[i]} HITS" for i in range(4)]
        last = max(out_frames.values()) if out_frames else len(states) - 1
        for k in range(int(0.8 * FPS)):
            st = dict(states[-1])
            st["chunks"] = []
            states.append(st)
        return SimResult(states, events, ranking, stats, slow=(max(0, last - 24), last + 6), finish_text="SPLASH!",
                         meta={"out_frames": out_frames, "draw": draw, "hits": hits})

    def _decide(self, p, pucks, r, star, rng, f, events):
        p.think = rng.randint(3, 7)
        dx, dy = p.x - CX, p.y - CY
        dist = math.hypot(dx, dy) or 1
        enemies = [q for q in pucks if q.alive and q is not p]
        tx, ty = CX, CY
        mode = "center"
        # Ausweichen: kommt jemand schnell auf mich zu?
        for q in enemies:
            rx, ry = p.x - q.x, p.y - q.y
            rd = math.hypot(rx, ry) or 1
            closing = (q.vx * rx + q.vy * ry) / rd
            if q.dashing and rd < 40 and closing > 80 and rng.random() < 0.55:
                side = 1 if rng.random() < 0.5 else -1
                nx, ny = -ry / rd * side, rx / rd * side
                # lieber zur Mitte ausweichen
                if (nx * -dx + ny * -dy) < 0:
                    nx, ny = -nx, -ny
                p.ax, p.ay = nx * ACC, ny * ACC
                p.think = rng.randint(4, 8)
                return
        if dist > r - 22:
            mode = "save"
        else:
            best, victim = -1e9, None
            for q in enemies:
                qd = math.hypot(q.x - CX, q.y - CY)
                gap = math.hypot(q.x - p.x, q.y - p.y)
                score = qd / r * 50 - gap * 0.4 + rng.uniform(0, 12) + (20 if q.i == getattr(p, "grudge", -1) else 0)
                if score > best:
                    best, victim = score, q
            if star and math.hypot(star[0] - p.x, star[1] - p.y) < 45 and not p.heavy:
                tx, ty = star
                mode = "star"
            elif victim:
                vx_, vy_ = victim.x - CX, victim.y - CY
                vd = math.hypot(vx_, vy_) or 1
                ox, oy = vx_ / vd, vy_ / vd
                # hinter den Gegner (Richtung Mitte) stellen und nach aussen rammen
                tx, ty = victim.x - ox * 22, victim.y - oy * 22
                mode = "attack"
                gx, gy = victim.x - p.x, victim.y - p.y
                gd = math.hypot(gx, gy) or 1
                align = (gx * ox + gy * oy) / gd
                if gd < 46 and align > 0.55 and p.cd == 0:
                    err = rng.gauss(0, 0.18)
                    ca, sa = math.cos(err), math.sin(err)
                    ux, uy = gx / gd, gy / gd
                    ux, uy = ux * ca - uy * sa, ux * sa + uy * ca
                    p.vx += ux * DASH
                    p.vy += uy * DASH
                    p.cd = DASH_CD
                    p.dashing = int(0.35 * FPS)
                    p.face = (ux, uy)
                    events.append((f, None, None, "dash"))
        mx, my = tx - p.x, ty - p.y
        md = math.hypot(mx, my) or 1
        # Bremsen beruecksichtigen
        want_vx, want_vy = mx / md * min(110, md * 3), my / md * min(110, md * 3)
        ax, ay = (want_vx - p.vx) * 4, (want_vy - p.vy) * 4
        a = math.hypot(ax, ay) or 1
        k = ACC * (1.2 if mode == "save" else 1.0) / a
        p.ax, p.ay = ax * k, ay * k
        if math.hypot(p.vx, p.vy) > 10:
            sp = math.hypot(p.vx, p.vy)
            p.face = (p.vx / sp, p.vy / sp)

    def _collide(self, a, b, f, events, hits):
        dx, dy = b.x - a.x, b.y - a.y
        d = math.hypot(dx, dy)
        if d >= 2 * PR or d == 0:
            return
        nx, ny = dx / d, dy / d
        ma, mb = (3.0 if a.heavy else 1.0), (3.0 if b.heavy else 1.0)
        rel = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
        overlap = 2 * PR - d
        a.x -= nx * overlap * mb / (ma + mb)
        a.y -= ny * overlap * mb / (ma + mb)
        b.x += nx * overlap * ma / (ma + mb)
        b.y += ny * overlap * ma / (ma + mb)
        if rel <= 0:
            return
        e = 0.95
        j = (1 + e) * rel / (1 / ma + 1 / mb)
        a.vx -= j / ma * nx
        a.vy -= j / ma * ny
        b.vx += j / mb * nx
        b.vy += j / mb * ny
        b.last_hit = (a.i, f)
        a.last_hit = (b.i, f)
        a.grudge, b.grudge = b.i, a.i
        if rel > 70:
            events.append((f, None, None, "hit"))
            hitter, victim = (a, b) if (a.vx * nx + a.vy * ny) > (b.vx * -nx + b.vy * -ny) else (b, a)
            hits[hitter.i] += 1
            if rel > 140:
                events.append((f, victim.i, "bad", None))
                events.append((f + 2, hitter.i, "smug", None))

    def exciting(self, res):
        if res.meta["draw"]:
            return False, "unentschieden"
        outs = sorted(res.meta["out_frames"].values())
        sec = res.seconds
        duel = (outs[-1] - outs[-2]) / FPS if len(outs) >= 3 else 0
        ok = 28 <= sec <= 44 and duel >= 4 and outs[0] / FPS > 6
        return ok, f"dauer={sec:.1f} duell={duel:.1f} erster={outs[0] / FPS:.1f}"

    def alive(self, st):
        return st["alive"]

    def values(self, st):
        return ["DASH" if st["cd"][i] == 0 and st["alive"][i] else ("..." if st["alive"][i] else "OUT") for i in range(4)]

    def status(self, st, f):
        return f"ICE {int(st['r'] / R0 * 100)}%"

    def draw(self, img, st, f, t):
        d = ImageDraw.Draw(img)
        y0, y1 = FIELD_Y0, FIELD_Y0 + FIELD_H
        d.rectangle([0, y0, 180, y1], fill=(18, 40, 92))
        for k in range(26):
            wy = y0 + (k * 23 + int(t * 6)) % FIELD_H
            wx = (k * 47 + int(math.sin(t + k) * 6)) % 180
            d.line([(wx, wy), (wx + 6, wy)], fill=(40, 80, 150))
            d.line([(wx + 2, wy - 1), (wx + 4, wy - 1)], fill=(70, 120, 190))
        r = st["r"]
        d.ellipse([CX - r - 3, CY - r + 1, CX + r + 3, CY + r + 6], fill=(10, 26, 60))
        d.ellipse([CX - r, CY - r + 3, CX + r, CY + r + 3], fill=(120, 170, 210))
        d.ellipse([CX - r, CY - r, CX + r, CY + r], fill=(196, 230, 248))
        d.ellipse([CX - r + 6, CY - r + 6, CX + r - 6, CY + r - 6], outline=(214, 240, 255))
        d.ellipse([CX - 10, CY - 10, CX + 10, CY + 10], outline=(160, 205, 235))
        for k in range(6):  # Risse
            a = k * 1.05 + 0.3
            d.line([(CX + math.cos(a) * r * 0.35, CY + math.sin(a) * r * 0.35),
                    (CX + math.cos(a + 0.12) * r * 0.75, CY + math.sin(a + 0.12) * r * 0.75)], fill=(170, 210, 235))
        d.ellipse([CX - r * 0.6, CY - r * 0.75, CX - r * 0.2, CY - r * 0.55], fill=(230, 246, 255))
        for (f0, x, y) in st["chunks"]:
            k = f - f0
            s = max(0, 4 - k // 6)
            d.rectangle([x - s, y - s + k // 3, x + s, y + s + k // 3], fill=(170, 210, 235))
        if st["star"]:
            sx, sy = st["star"]
            rr = 5 + (f // 5) % 2
            pts = []
            for k in range(10):
                a = -math.pi / 2 + k * math.pi / 5
                rad = rr if k % 2 == 0 else rr / 2.3
                pts.append((sx + math.cos(a) * rad, sy + math.sin(a) * rad))
            d.polygon(pts, fill=GOLD, outline=INK)
        order = sorted(range(4), key=lambda i: st["pucks"][i][1])
        for i in order:
            x, y, vx, vy, alive, fall, heavy, dashing, face = st["pucks"][i]
            c = CHARACTERS[i]
            if not alive:
                if fall is None:
                    continue
                k = f - fall
                if k < 26:
                    s = max(1, int(PR * (1 - k / 26)))
                    d.ellipse([x - s, y - s + k // 4, x + s, y + s + k // 4], fill=darken(c["color"], 0.3))
                    for ring in range(2):
                        rr = k * 0.9 + ring * 5
                        if rr < 22:
                            d.ellipse([x - rr, y - rr * 0.5 + 4, x + rr, y + rr * 0.5 + 4], outline=(150, 200, 255))
                continue
            if dashing:
                sp = math.hypot(vx, vy) or 1
                for k in range(1, 4):
                    tx, ty = x - vx / sp * k * 5, y - vy / sp * k * 5
                    d.ellipse([tx - PR + k, ty - PR + k, tx + PR - k, ty + PR - k], fill=lighten(c["color"], 0.3 + k * 0.15))
            d.ellipse([x - PR, y - PR + 3, x + PR, y + PR + 3], fill=(90, 130, 170))
            col = c["color"]
            if heavy and (f // 3) % 2:
                col = GOLD
            d.ellipse([x - PR - 1, y - PR - 1, x + PR + 1, y + PR + 1], fill=INK)
            d.ellipse([x - PR, y - PR, x + PR, y + PR], fill=darken(col, 0.3))
            d.ellipse([x - PR + 1, y - PR, x + PR - 1, y + PR - 3], fill=col)
            d.ellipse([x - 4, y - 6, x - 1, y - 4], fill=lighten(col, 0.6))
            fx, fy = face
            for s in (-1, 1):
                ex = x + fx * 3 + (-fy) * s * 3
                ey = y - 2 + fy * 2 + fx * s * 1
                d.rectangle([ex - 1, ey - 1, ex, ey + 1], fill=WHITE)
                d.point((ex - (fx < 0) * 1, ey), fill=INK)
            draw_text(img, (int(x), int(y) - PR - 10), str(i + 1), c["color"], center=True, shadow=INK)


if __name__ == "__main__":
    from partykit import run_cli
    run_cli(SumoIce)
