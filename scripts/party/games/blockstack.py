# ruff: noqa: E501
"""BLOCK STACK: vier Schaechte mit fallenden Bloecken. Wer 2+ Reihen abraeumt, schickt den
anderen Muell-Reihen. Wer oben anstoesst, ist raus.

Bots bewerten fuer jeden Stein alle Positionen und Drehungen (Loecher, Hoehe, Unebenheit,
abgeraeumte Reihen) -- wie ein guter Spieler. Unter Druck greifen sie manchmal daneben.
"""
import os
import random
import sys

import numpy as np
from PIL import ImageDraw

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

COLS, ROWS = 8, 38
CELL = 5
WELL_W = COLS * CELL
GAP = (180 - 4 * WELL_W) // 5
WY0 = FIELD_Y0 + 34
SHAPES = {
    "I": [(0, 1), (1, 1), (2, 1), (3, 1)], "O": [(1, 0), (2, 0), (1, 1), (2, 1)],
    "T": [(1, 0), (0, 1), (1, 1), (2, 1)], "S": [(1, 0), (2, 0), (0, 1), (1, 1)],
    "Z": [(0, 0), (1, 0), (1, 1), (2, 1)], "L": [(2, 0), (0, 1), (1, 1), (2, 1)],
    "J": [(0, 0), (0, 1), (1, 1), (2, 1)],
}
NAMES = list(SHAPES)
GARBAGE = 9


def rotations(name):
    cells = SHAPES[name]
    out, seen = [], set()
    cur = cells
    for _ in range(4):
        mx, my = min(x for x, _ in cur), min(y for _, y in cur)
        norm = tuple(sorted((x - mx, y - my) for x, y in cur))
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
        cur = [(-y, x) for x, y in cur]
    return out


ROTS = {n: rotations(n) for n in NAMES}


def drop_y(board, cells, x):
    y = 0
    while True:
        for cx, cy in cells:
            yy = y + cy + 1
            if yy >= ROWS or board[yy, x + cx]:
                return y
        y += 1


def evaluate(board):
    filled = board > 0
    heights = np.where(filled.any(0), ROWS - filled.argmax(0), 0)
    holes = 0
    for c in range(COLS):
        col = filled[:, c]
        if col.any():
            top = col.argmax()
            holes += int((~col[top:]).sum())
    bump = int(np.abs(np.diff(heights)).sum())
    return heights, holes, bump


class BlockStack:
    NO = 1
    NAME = "BLOCK STACK"
    SONG = "blockstack"   # platform/public/music/blockstack.mp3 (gleiche Musik wie online)
    RULE = "CLEAR LINES - SEND TRASH"
    MUSIC = {"bpm": 156,
             "bass": ["D2", "D3", "D2", "D3", "A#1", "A#2", "A#1", "A#2", "C2", "C3", "C2", "C3", "A1", "A2", "C#2", "E2"],
             "lead": ["A5", "F5", "D5", "F5", "A5", None, "G5", "F5", "E5", "G5", "A#5", "A5", "G5", None, "F5", "E5",
                      "F5", "D5", "A4", "D5", "F5", None, "E5", "D5", "C#5", "E5", "A5", "G5", "E5", None, "C#5", None]}

    def simulate(self, seed):
        rng = random.Random(seed)
        boards = [np.zeros((ROWS, COLS), np.uint8) for _ in range(4)]
        bag_seed = rng.randrange(10 ** 9)
        seqs = [random.Random(bag_seed) for _ in range(4)]   # alle bekommen dieselbe Steinfolge
        idx = [0] * 4
        pieces = [None] * 4    # dict(name, cells, x, y, tx, trot, phase)
        alive = [True] * 4
        lines = [0] * 4
        sent = [0] * 4
        pending_g = [0] * 4
        clear_fx = [[] for _ in range(4)]   # (frame, rows)
        flash = [0] * 4
        states, events, out_order, out_frames = [], [], [], {}
        f = 0
        bags = [[] for _ in range(4)]

        def next_name(i):
            if not bags[i]:
                bags[i] = NAMES[:]
                seqs[i].shuffle(bags[i])
            idx[i] += 1
            return bags[i].pop()

        def plan(i, name):
            board = boards[i]
            danger = evaluate(board)[0].max() > ROWS * 0.55
            options = []
            for r, cells in enumerate(ROTS[name]):
                w = max(x for x, _ in cells) + 1
                for x in range(COLS - w + 1):
                    y = drop_y(board, cells, x)
                    if y + min(cy for _, cy in cells) < 0:
                        continue
                    b = board.copy()
                    for cx, cy in cells:
                        b[y + cy, x + cx] = 1
                    full = int((b > 0).all(1).sum())
                    if full:
                        b = np.vstack([np.zeros((full, COLS), np.uint8), b[~(b > 0).all(1)]])
                    heights, holes, bump = evaluate(b)
                    score = (-0.51 * heights.sum() - 3.6 * holes - 0.18 * bump + 0.76 * full * (1.6 if full >= 2 else 1)
                             - (0.0 if not danger else 0.4 * heights.max()))
                    options.append((score, r, x))
            if not options:
                return None
            options.sort(reverse=True)
            stress = 0.06 + f / FPS * 0.006 + (0.08 if danger else 0)
            pick = options[0]
            if rng.random() < stress and len(options) > 2:
                pick = options[rng.randint(1, min(4, len(options) - 1))]
            return pick

        def spawn(i):
            name = next_name(i)
            p = plan(i, name)
            if p is None:
                return False
            _, r, x = p
            cells = ROTS[name][r]
            sx = 3
            for cx, cy in cells:
                if boards[i][cy, min(COLS - 1, sx + cx)]:
                    return False
            pieces[i] = {"name": name, "cells": cells, "x": min(sx, COLS - 1 - max(c for c, _ in cells)),
                         "y": 0.0, "tx": x, "think": rng.randint(4, 8)}
            return True

        for i in range(4):
            spawn(i)
        while f < 80 * FPS and sum(alive) > 1:
            t = f / FPS
            gravity = (6 + t * 0.55) / FPS      # Reihen pro Frame
            # Druck: ab 8 s bekommt alle 4 s (ab 20 s alle 3 s, ab 28 s doppelt) jeder Muell
            period = int((4 if t < 20 else 3) * FPS)
            if f > 8 * FPS and f % period == 0:
                for i in range(4):
                    if alive[i]:
                        pending_g[i] += 1 if t < 28 else 2
            for i in range(4):
                if not alive[i] or pieces[i] is None:
                    continue
                p = pieces[i]
                board = boards[i]
                if p["think"] > 0:
                    p["think"] -= 1
                    continue
                if p["x"] != p["tx"]:
                    p["x"] += 1 if p["tx"] > p["x"] else -1
                    continue
                landing = drop_y(board, p["cells"], p["x"])
                fast = gravity * (3.0 if t > 8 else 2.2)
                p["y"] = min(landing, p["y"] + fast)
                if p["y"] < landing:
                    continue
                y = landing
                for cx, cy in p["cells"]:
                    board[y + cy, p["x"] + cx] = i + 1
                events.append((f, None, None, "drop"))
                full_rows = [r for r in range(ROWS) if (board[r] > 0).all()]
                if full_rows:
                    n = len(full_rows)
                    lines[i] += n
                    clear_fx[i].append((f, full_rows))
                    keep = board[~(board > 0).all(1)]
                    boards[i] = board = np.vstack([np.zeros((n, COLS), np.uint8), keep])
                    events.append((f, None, None, "clear"))
                    attack = {1: 0, 2: 1, 3: 2, 4: 4}[min(n, 4)]
                    if attack:
                        targets = [j for j in range(4) if j != i and alive[j]]
                        tgt = rng.choice(targets)
                        if n >= 4:
                            for j in targets:
                                pending_g[j] += 2
                        pending_g[tgt] += attack
                        sent[i] += attack
                        events.append((f, i, "good" if n >= 3 else "smug", "garbage"))
                        events.append((f + 4, tgt, "bad", None))
                        flash[tgt] = 8
                # Muell kommt an, wenn der Stein liegt
                if pending_g[i]:
                    g = min(pending_g[i], 4)
                    pending_g[i] -= g
                    hole = rng.randrange(COLS)
                    rows = np.full((g, COLS), GARBAGE, np.uint8)
                    rows[:, hole] = 0
                    if (board[:g] > 0).any():
                        boards[i] = board = np.vstack([board[g:], rows])
                        self._out(i, f, alive, out_order, out_frames, events)
                        pieces[i] = None
                        continue
                    boards[i] = board = np.vstack([board[g:], rows])
                heights = evaluate(board)[0]
                if heights.max() > ROWS * 0.7 and rng.random() < 0.3:
                    events.append((f, i, "bad", None))
                if not spawn(i):
                    self._out(i, f, alive, out_order, out_frames, events)
                    pieces[i] = None
            states.append({"boards": [b.copy() for b in boards],
                           "pieces": [None if p is None else (p["cells"], p["x"], p["y"], p["name"]) for p in pieces],
                           "alive": list(alive), "lines": list(lines), "fx": [[c for c in fx if f - c[0] < 8] for fx in clear_fx],
                           "pending": list(pending_g), "flash": list(flash), "t": t})
            flash = [max(0, v - 1) for v in flash]
            f += 1
        alive_idx = [i for i in range(4) if alive[i]]
        if len(alive_idx) > 1:
            alive_idx.sort(key=lambda i: evaluate(boards[i])[0].max())
            for i in alive_idx[1:][::-1]:
                out_order.append(i)
            alive_idx = alive_idx[:1]
        draw = not alive_idx
        winner = alive_idx[0] if alive_idx else out_order.pop()
        ranking = [winner] + out_order[::-1]
        stats = [f"{lines[i]} LINES" for i in range(4)]
        last = max(out_frames.values()) if out_frames else len(states) - 1
        for _ in range(int(0.5 * FPS)):
            states.append(states[-1])
        return SimResult(states, events, ranking, stats, slow=(max(0, last - 20), last + 4), finish_text="KO!",
                         meta={"out_frames": out_frames, "sent": sent, "draw": draw})

    def _out(self, i, f, alive, out_order, out_frames, events):
        alive[i] = False
        out_order.append(i)
        out_frames[i] = f
        events.append((f, i, "out", "out"))

    def exciting(self, res):
        outs = sorted(res.meta["out_frames"].values())
        sec = res.seconds
        duel = (outs[-1] - outs[-2]) / FPS if len(outs) >= 3 else 0
        ok = 30 <= sec <= 44 and duel >= 2.5 and len(outs) == 3 and not res.meta["draw"]
        return ok, f"dauer={sec:.1f} duell={duel:.1f}"

    def alive(self, st):
        return st["alive"]

    def values(self, st):
        return [f"{st['lines'][i]} LN" if st["alive"][i] else "OUT" for i in range(4)]

    def status(self, st, f):
        t = int(st["t"])
        return f"{t // 60}:{t % 60:02d}"

    def draw(self, img, st, f, t):
        d = ImageDraw.Draw(img)
        for i, c in enumerate(CHARACTERS):
            x0 = GAP + i * (WELL_W + GAP)
            alive = st["alive"][i]
            col = c["color"] if alive else GREY
            shake = ((f % 2) * 2 - 1) if st["flash"][i] > 4 else 0
            x0 += shake
            # Kopf mit Nummer
            d.rectangle([x0 - 2, WY0 - 30, x0 + WELL_W + 1, WY0 - 18], fill=col)
            draw_text(img, (x0 + WELL_W // 2, WY0 - 27), f"P{i + 1}", WHITE if alive else INK, center=True)
            # Muell-Anzeige (rote Balken) neben dem Schacht
            pend = st["pending"][i]
            d.rectangle([x0 - 2, WY0 - 2, x0 + WELL_W + 1, WY0 + ROWS * CELL + 1], fill=col)
            d.rectangle([x0, WY0, x0 + WELL_W - 1, WY0 + ROWS * CELL - 1], fill=(14, 12, 30))
            for gx in range(1, COLS):
                d.line([(x0 + gx * CELL, WY0), (x0 + gx * CELL, WY0 + ROWS * CELL - 1)], fill=(22, 20, 42))
            # Gefahrenlinie
            d.line([(x0, WY0 + 4 * CELL), (x0 + WELL_W - 1, WY0 + 4 * CELL)], fill=(70, 30, 50))
            board = st["boards"][i]
            ys, xs = np.nonzero(board)
            for y, x in zip(ys, xs):
                v = board[y, x]
                if not alive:
                    bc = (70, 68, 90)
                elif v == GARBAGE:
                    bc = (110, 106, 130)
                else:
                    bc = CHARACTERS[v - 1]["color"]
                self._cell(d, x0 + x * CELL, WY0 + y * CELL, bc)
            p = st["pieces"][i]
            if p and alive:
                cells, px, py, _n = p
                # Schatten
                land = drop_y(board, cells, px)
                for cx, cy in cells:
                    gx, gy = x0 + (px + cx) * CELL, WY0 + (land + cy) * CELL
                    d.rectangle([gx, gy, gx + CELL - 1, gy + CELL - 1], outline=darken(c["color"], 0.4))
                for cx, cy in cells:
                    self._cell(d, x0 + (px + cx) * CELL, WY0 + int((py + cy) * CELL), lighten(c["color"], 0.25))
            for f0, rows in st["fx"][i]:
                k = f - f0
                for r in rows:
                    yy = WY0 + r * CELL
                    w = int(WELL_W / 2 * (1 - k / 8))
                    d.rectangle([x0 + WELL_W // 2 - w, yy, x0 + WELL_W // 2 + w, yy + CELL - 1], fill=WHITE)
            if pend:
                h = min(ROWS, pend) * CELL
                d.rectangle([x0 - 2, WY0 + ROWS * CELL - h, x0 - 1, WY0 + ROWS * CELL], fill=(255, 60, 60))
            if not alive:
                d.rectangle([x0, WY0 + 70, x0 + WELL_W - 1, WY0 + 88], fill=INK)
                draw_text(img, (x0 + WELL_W // 2, WY0 + 76), "OUT", (255, 80, 80), center=True)
            draw_text(img, (x0 + WELL_W // 2, WY0 + ROWS * CELL + 5), f"{st['lines'][i]}", c["light"] if alive else GREY,
                      center=True)
        _ = GOLD

    @staticmethod
    def _cell(d, x, y, col):
        d.rectangle([x, y, x + CELL - 1, y + CELL - 1], fill=col)
        d.line([(x, y), (x + CELL - 2, y)], fill=lighten(col, 0.45))
        d.line([(x, y + CELL - 1), (x + CELL - 1, y + CELL - 1)], fill=darken(col, 0.4))
        d.line([(x + CELL - 1, y), (x + CELL - 1, y + CELL - 1)], fill=darken(col, 0.4))


if __name__ == "__main__":
    from partykit import run_cli
    run_cli(BlockStack)
