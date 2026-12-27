# ruff: noqa: E501
"""LIGHT SNAKES: vier Leuchtschlangen ziehen eine Wand hinter sich her. Wer zuletzt faehrt, gewinnt.

Bots entscheiden bei jedem Schritt zwischen geradeaus, links und rechts: Sie bewerten den
freien Raum hinter jeder Option, sammeln Boost-Kugeln ein und versuchen, Gegnern den Weg
abzuschneiden. Manchmal reagieren sie zu spaet -- wie echte Spieler.
"""
import math
import os
import random
import sys

import numpy as np
from PIL import ImageDraw
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from partykit import (  # noqa: E402
    CHARACTERS,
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

CELL = 4
COLS, ROWS = 44, 60
GX0 = (180 - COLS * CELL) // 2
GY0 = FIELD_Y0 + 8
DIRS = [(0, -1), (1, 0), (0, 1), (-1, 0)]  # hoch, rechts, runter, links
STARTS = [(11, 48, 0), (32, 11, 2), (8, 22, 1), (35, 37, 3)]
DEAD = 9


class LightSnakes:
    NO = 2
    NAME = "LIGHT SNAKES"
    SONG = "snakes"   # platform/public/music/snakes.mp3 (gleiche Musik wie online)
    RULE = "DON'T HIT ANY WALL"
    MUSIC = {"bpm": 140,
             "bass": ["E2", "E2", "E3", "E2", "D2", "D2", "D3", "D2", "C2", "C2", "C3", "C2", "D2", "D2", "B2", "D3"],
             "lead": ["E5", None, "B4", "E5", "G5", None, "F#5", "E5", "D5", None, "A4", "D5", "F#5", None, "E5", "D5",
                      "C5", None, "G4", "C5", "E5", "G5", "F#5", "E5", "D5", "F#5", "A5", None, "B5", None, None, None]}

    def simulate(self, seed):
        rng = random.Random(seed)
        grid = np.zeros((ROWS, COLS), np.uint8)   # 0 frei, 1..4 Spur, DEAD tote Spur
        heads = []
        for i, (x, y, d) in enumerate(STARTS):
            heads.append([x, y, d])
            grid[y, x] = i + 1
        alive = [True] * 4
        boost = [0] * 4
        acc = [0.0] * 4
        orbs = []
        explosions = []
        states, events, out_order, out_frames = [], [], [], {}
        f = 0
        orb_timer = int(3 * FPS)
        while f < 75 * FPS and sum(alive) > 1:
            t = f / FPS
            base = 7.0 + t * 0.22
            if orb_timer <= 0 and len(orbs) < 2:
                for _ in range(30):
                    ox, oy = rng.randrange(3, COLS - 3), rng.randrange(3, ROWS - 3)
                    if grid[oy - 1:oy + 2, ox - 1:ox + 2].sum() == 0:
                        orbs.append((ox, oy))
                        break
                orb_timer = int(rng.uniform(3, 5) * FPS)
            orb_timer -= 1
            steps = []
            for i in range(4):
                if alive[i]:
                    acc[i] += (base * (1.7 if boost[i] else 1.0)) / FPS
                    n = int(acc[i])
                    acc[i] -= n
                    steps.append(n)
                else:
                    steps.append(0)
                boost[i] = max(0, boost[i] - 1)
            for sub in range(max(steps) if steps else 0):
                movers = [i for i in range(4) if alive[i] and steps[i] > sub]
                if not movers:
                    break
                free = grid == 0
                lab, _ = ndimage.label(free)
                sizes = np.bincount(lab.ravel())
                new = {}
                for i in movers:
                    heads[i][2] = self._choose(i, heads, grid, lab, sizes, orbs, alive, rng, t)
                    x, y, d = heads[i]
                    new[i] = (x + DIRS[d][0], y + DIRS[d][1])
                crashed = set()
                for i, (nx, ny) in new.items():
                    if not (0 <= nx < COLS and 0 <= ny < ROWS) or grid[ny, nx] != 0:
                        crashed.add(i)
                    elif any(j != i and new[j] == (nx, ny) for j in new):
                        crashed.add(i)
                for i in new:
                    if i in crashed:
                        continue
                    nx, ny = new[i]
                    heads[i][0], heads[i][1] = nx, ny
                    grid[ny, nx] = i + 1
                    if (nx, ny) in orbs:
                        orbs.remove((nx, ny))
                        boost[i] = int(2.2 * FPS)
                        events.append((f, i, "good", "power"))
                    else:
                        free_n = sum(1 for dx, dy in DIRS if 0 <= nx + dx < COLS and 0 <= ny + dy < ROWS
                                     and grid[ny + dy, nx + dx] == 0)
                        if free_n == 1 and rng.random() < 0.25:
                            events.append((f, i, "bad", None))
                order = list(crashed)
                rng.shuffle(order)
                for i in order:
                    alive[i] = False
                    out_order.append(i)
                    out_frames[i] = f
                    nx, ny = new[i]
                    owner = None
                    if 0 <= nx < COLS and 0 <= ny < ROWS and 1 <= grid[ny, nx] <= 4:
                        owner = grid[ny, nx] - 1
                    grid[grid == i + 1] = DEAD
                    explosions.append((f, heads[i][0], heads[i][1], i))
                    events.append((f, i, "out", "boom"))
                    if owner is not None and owner != i and alive[owner]:
                        events.append((f + 3, owner, "smug", None))
                if sum(alive) <= 1:
                    break
            states.append({"grid": grid.copy(), "heads": [tuple(h) for h in heads], "alive": list(alive),
                           "boost": [b > 0 for b in boost], "orbs": list(orbs),
                           "expl": [e for e in explosions if f - e[0] < 20], "t": t})
            f += 1
        alive_idx = [i for i in range(4) if alive[i]]
        draw = len(alive_idx) == 0
        if len(alive_idx) > 1:  # Zeitlimit (selten): der mit mehr freiem Raum gewinnt
            rng.shuffle(alive_idx)
            out_order += alive_idx[1:]
            alive_idx = alive_idx[:1]
        winner = alive_idx[0] if alive_idx else out_order.pop()
        ranking = [winner] + out_order[::-1]
        stats = []
        for i in range(4):
            if i in out_frames and i != winner:
                s = out_frames[i] / FPS
                stats.append(f"OUT {int(s // 60)}:{int(s % 60):02d}")
            else:
                stats.append("SURVIVED")
        last = max(out_frames.values()) if out_frames else len(states) - 1
        # ein paar Frames nach dem letzten Crash zeigen
        for _ in range(int(0.6 * FPS)):
            st = dict(states[-1])
            st["expl"] = [e for e in explosions if f - e[0] < 20]
            states.append(st)
            f += 1
        return SimResult(states, events, ranking, stats, slow=(max(0, last - 25), last + 4), finish_text="KO!",
                         meta={"out_frames": out_frames, "draw": draw})

    def _choose(self, i, heads, grid, lab, sizes, orbs, alive, rng, t):
        x, y, d = heads[i]
        late = rng.random() < 0.002 + t * 0.00035   # zu spaete Reaktion
        best, best_d = -1e9, d
        for turn in (0, -1, 1):
            nd = (d + turn) % 4
            nx, ny = x + DIRS[nd][0], y + DIRS[nd][1]
            if not (0 <= nx < COLS and 0 <= ny < ROWS) or grid[ny, nx] != 0:
                score = -1e6 + rng.random()
            elif late:
                score = rng.random() * 10 - turn * turn * 3
            else:
                area = sizes[lab[ny, nx]]
                free_n = sum(1 for dx, dy in DIRS if 0 <= nx + dx < COLS and 0 <= ny + dy < ROWS
                             and grid[ny + dy, nx + dx] == 0)
                score = min(area, 400) * 1.0 + free_n * 6 - (turn != 0) * 4 + rng.uniform(0, 10)
                for ox, oy in orbs:
                    dist = abs(ox - nx) + abs(oy - ny)
                    if dist < 12:
                        score += (12 - dist) * 4
                # Angriff: vor den Kopf eines Gegners setzen
                for j in range(4):
                    if j == i or not alive[j]:
                        continue
                    hx, hy, hd = heads[j]
                    px, py = hx + DIRS[hd][0] * 3, hy + DIRS[hd][1] * 3
                    dist = abs(px - nx) + abs(py - ny)
                    if dist < 6:
                        score += (6 - dist) * 5
            if score > best:
                best, best_d = score, nd
        return best_d

    def exciting(self, res):
        if res.meta["draw"]:
            return False, "unentschieden"
        outs = sorted(res.meta["out_frames"].values())
        sec = res.seconds
        duel = (outs[-1] - outs[-2]) / FPS if len(outs) >= 3 else 0
        ok = 28 <= sec <= 46 and duel >= 4
        return ok, f"dauer={sec:.1f} duell={duel:.1f}"

    def alive(self, st):
        return st["alive"]

    def values(self, st):
        return ["BOOST" if st["boost"][i] else ("ALIVE" if st["alive"][i] else "OUT") for i in range(4)]

    def status(self, st, f):
        return f"SPEED {int(7 + st['t'] * 0.22)}"

    def draw(self, img, st, f, t):
        d = ImageDraw.Draw(img)
        x1, y1 = GX0 + COLS * CELL, GY0 + ROWS * CELL
        d.rectangle([GX0 - 2, GY0 - 2, x1 + 1, y1 + 1], outline=(90, 80, 150))
        d.rectangle([GX0 - 1, GY0 - 1, x1, y1], fill=(14, 12, 30))
        for gx in range(0, COLS, 4):
            for gy in range(0, ROWS, 4):
                d.point((GX0 + gx * CELL + 1, GY0 + gy * CELL + 1), fill=(40, 36, 72))
        grid = st["grid"]
        ys, xs = np.nonzero(grid)
        for y, x in zip(ys, xs):
            v = grid[y, x]
            col = (64, 60, 84) if v == DEAD else darken(CHARACTERS[v - 1]["color"], 0.15)
            px, py = GX0 + x * CELL, GY0 + y * CELL
            d.rectangle([px, py, px + CELL - 1, py + CELL - 1], fill=col)
            if v != DEAD:
                d.point((px + 1, py + 1), fill=lighten(col, 0.35))
        for ox, oy in st["orbs"]:
            px, py = GX0 + ox * CELL + 1, GY0 + oy * CELL + 1
            r = 3 + (f // 4) % 2
            d.polygon([(px, py - r), (px + r, py), (px, py + r), (px - r, py)], fill=GOLD)
            d.point((px, py), fill=WHITE)
        for i, (x, y, _d) in enumerate(st["heads"]):
            if not st["alive"][i]:
                continue
            c = CHARACTERS[i]
            px, py = GX0 + x * CELL, GY0 + y * CELL
            if st["boost"][i]:
                d.ellipse([px - 4, py - 4, px + CELL + 3, py + CELL + 3], outline=GOLD)
            d.rectangle([px - 2, py - 2, px + CELL + 1, py + CELL + 1], fill=INK)
            d.rectangle([px - 1, py - 1, px + CELL, py + CELL], fill=lighten(c["color"], 0.45))
            d.rectangle([px + 1, py + 1, px + 2, py + 2], fill=WHITE)
            tx = min(max(px + 2, 6), 174)
            ty = py - 12 if py > GY0 + 14 else py + 8
            draw_text(img, (tx, ty), str(i + 1), c["color"], center=True, shadow=INK)
        for (f0, x, y, i) in st["expl"]:
            k = f - f0
            if k < 0:
                continue
            col = CHARACTERS[i]["color"]
            cx, cy = GX0 + x * CELL + 2, GY0 + y * CELL + 2
            r = 2 + k * 1.3
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=WHITE if k < 4 else col)
            for a in range(8):
                ang = a * math.pi / 4 + i
                d.point((cx + math.cos(ang) * r * 1.4, cy + math.sin(ang) * r * 1.4), fill=col)
        _ = GREY


if __name__ == "__main__":
    from partykit import run_cli
    run_cli(LightSnakes)
