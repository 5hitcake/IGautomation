# ruff: noqa: E501
"""COIN MAZE: Labyrinth voller Muenzen, Schleim-Monster jagen die Spieler. Wer nach der Zeit
die meisten Muenzen hat, gewinnt. Wer erwischt wird, verliert ein Viertel seiner Muenzen.
Kristalle machen kurz unbesiegbar -- dann kann man Monster fangen (+5).

Bots planen Wege mit Gefahrenkarte (Naehe zu Monstern kostet), holen Kristalle, wenn es eng
wird, und jagen Monster, solange der Kristall wirkt.
"""
import heapq
import math
import os
import random
import sys

from PIL import ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from partykit import (  # noqa: E402
    CHARACTERS,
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

MC, MR = 15, 21
CELL = 11
MX0 = (180 - MC * CELL) // 2
MY0 = FIELD_Y0 + 8
GAME_S = 38
STARTS = [(1, MR - 2), (MC - 2, 1), (1, 1), (MC - 2, MR - 2)]
DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
SLIME = (90, 220, 110)


def make_maze(rng):
    """Symmetrisches Labyrinth mit Schleifen. True = Wand."""
    half = MC // 2 + 1
    wall = [[True] * MC for _ in range(MR)]
    stack = [(1, 1)]
    wall[1][1] = False
    while stack:
        x, y = stack[-1]
        nb = [(x + dx * 2, y + dy * 2, dx, dy) for dx, dy in DIRS
              if 1 <= x + dx * 2 < half and 1 <= y + dy * 2 < MR - 1 and wall[y + dy * 2][x + dx * 2]]
        if not nb:
            stack.pop()
            continue
        nx, ny, dx, dy = rng.choice(nb)
        wall[y + dy][x + dx] = False
        wall[ny][nx] = False
        stack.append((nx, ny))
    # Schleifen: zusaetzliche Durchbrueche
    for y in range(1, MR - 1):
        for x in range(1, half):
            if wall[y][x] and rng.random() < 0.32:
                h = not wall[y][x - 1] and x + 1 < MC and not wall[y][x + 1]
                v = not wall[y - 1][x] and not wall[y + 1][x]
                if h != v:
                    wall[y][x] = False
    # Mittelachse oeffnen, damit beide Haelften verbunden sind
    for y in range(1, MR - 1, 2):
        if rng.random() < 0.6:
            wall[y][half - 1] = False
    for y in range(MR):  # spiegeln
        for x in range(half, MC):
            wall[y][x] = wall[y][MC - 1 - x]
    # Monster-Hoehle in der Mitte frei
    cy = MR // 2
    for x in range(MC // 2 - 1, MC // 2 + 2):
        wall[cy][x] = False
    wall[cy - 1][MC // 2] = False
    wall[cy + 1][MC // 2] = False
    return wall


def neighbors(wall, x, y):
    for dx, dy in DIRS:
        nx, ny = x + dx, y + dy
        if 0 <= nx < MC and 0 <= ny < MR and not wall[ny][nx]:
            yield nx, ny


def bfs(wall, src):
    dist = {src: 0}
    q = [src]
    for p in q:
        for n in neighbors(wall, *p):
            if n not in dist:
                dist[n] = dist[p] + 1
                q.append(n)
    return dist


class Mover:
    def __init__(self, x, y, speed):
        self.x, self.y = x, y          # aktuelles Feld
        self.nx, self.ny = x, y        # Zielfeld
        self.prog = 0.0
        self.speed = speed
        self.dir = (0, 0)

    @property
    def pos(self):
        return (self.x + (self.nx - self.x) * self.prog, self.y + (self.ny - self.y) * self.prog)


class CoinMaze:
    NO = 3
    NAME = "COIN MAZE"
    SONG = "coinmaze"   # platform/public/music/coinmaze.mp3 (gleiche Musik wie online)
    RULE = "MOST COINS WINS - AVOID SLIMES"
    MUSIC = {"bpm": 132,
             "bass": ["C3", None, "G2", None, "A#2", None, "F2", None, "G#2", None, "D#2", None, "G2", "G2", "B2", "D3"],
             "lead": ["C5", "D#5", "G5", "D#5", "C5", None, "A#4", "C5", "D5", "F5", "A#5", "F5", "D5", None, "C5", "D5",
                      "D#5", "G5", "C6", "G5", "D#5", None, "D5", "C5", "B4", "D5", "G5", "F5", "D5", None, "B4", None]}

    def simulate(self, seed):
        rng = random.Random(seed)
        wall = make_maze(rng)
        open_cells = [(x, y) for y in range(MR) for x in range(MC) if not wall[y][x]]
        cave = (MC // 2, MR // 2)
        coins = {c: 1 for c in open_cells if c not in STARTS and abs(c[0] - cave[0]) + abs(c[1] - cave[1]) > 1}
        eaten_at = {}
        gem_spots = [(3, 5), (MC - 4, 5), (3, MR - 6), (MC - 4, MR - 6)]
        gem_spots = [min(open_cells, key=lambda c: abs(c[0] - g[0]) + abs(c[1] - g[1])) for g in gem_spots]
        gems = set(gem_spots)
        gem_back = {}
        for g in gems:
            coins.pop(g, None)
        players = [Mover(x, y, 6.2) for x, y in STARTS]
        score = [0] * 4
        power = [0] * 4
        stun = [0] * 4
        monsters = [Mover(cave[0], cave[1], 4.6) for _ in range(3)]
        m_release = [int(1.5 * FPS), int(5 * FPS), int(10 * FPS)]
        m_scared = [0] * 3
        m_home = [0] * 3
        states, events = [], []
        lead_hist = []
        frames = GAME_S * FPS
        pops = []
        for f in range(frames):
            t = f / FPS
            for m, mv in enumerate(monsters):
                mv.speed = (4.6 + t * 0.05) * (0.55 if m_scared[m] else 1.0)
            # Muenzen wachsen nach 10 s nach
            for c, fe in list(eaten_at.items()):
                if f - fe > 10 * FPS:
                    coins[c] = 3 if rng.random() < 0.08 else 1
                    del eaten_at[c]
            for g, fb in list(gem_back.items()):
                if f >= fb:
                    gems.add(g)
                    del gem_back[g]
            # Spieler
            for i, p in enumerate(players):
                if stun[i]:
                    stun[i] -= 1
                    continue
                if p.prog == 0.0 and (p.nx, p.ny) == (p.x, p.y):
                    nxt = self._player_step(i, p, players, monsters, m_scared, m_release, f, coins, gems, power, wall, rng)
                    if nxt:
                        p.nx, p.ny = nxt
                        p.dir = (nxt[0] - p.x, nxt[1] - p.y)
                if (p.nx, p.ny) != (p.x, p.y):
                    p.prog += p.speed / FPS * (1.25 if power[i] else 1.0)
                    if p.prog >= 1.0:
                        p.x, p.y, p.prog = p.nx, p.ny, 0.0
                        c = (p.x, p.y)
                        if c in coins:
                            score[i] += coins[c]
                            events.append((f, None, None, "coin"))
                            if coins[c] > 1:
                                events.append((f, i, "good", None))
                            del coins[c]
                            eaten_at[c] = f
                        if c in gems:
                            gems.discard(c)
                            gem_back[c] = f + 12 * FPS
                            power[i] = int(4.5 * FPS)
                            for m in range(3):
                                if m_release[m] <= 0 and not m_home[m]:
                                    m_scared[m] = int(4.5 * FPS)
                            events.append((f, i, "good", "power"))
                power[i] = max(0, power[i] - 1)
            # Monster
            for m, mv in enumerate(monsters):
                if m_release[m] > 0:
                    m_release[m] -= 1
                    continue
                if m_home[m]:
                    m_home[m] -= 1
                    continue
                m_scared[m] = max(0, m_scared[m] - 1)
                if mv.prog == 0.0:
                    nxt = self._monster_step(mv, players, stun, m_scared[m], wall, rng)
                    mv.nx, mv.ny = nxt
                    mv.dir = (nxt[0] - mv.x, nxt[1] - mv.y)
                mv.prog += mv.speed / FPS
                if mv.prog >= 1.0:
                    mv.x, mv.y, mv.prog = mv.nx, mv.ny, 0.0
            # Kollisionen
            for m, mv in enumerate(monsters):
                if m_release[m] > 0 or m_home[m]:
                    continue
                mx, my = mv.pos
                for i, p in enumerate(players):
                    if stun[i]:
                        continue
                    px, py = p.pos
                    if abs(px - mx) + abs(py - my) < 0.7:
                        if m_scared[m] and power[i]:
                            score[i] += 5
                            pops.append((f, px, py, "+5", i))
                            m_home[m] = int(3 * FPS)
                            m_scared[m] = 0
                            mv.x, mv.y, mv.nx, mv.ny, mv.prog = cave[0], cave[1], cave[0], cave[1], 0.0
                            events.append((f, i, "smug", "zap"))
                        elif not power[i]:
                            lost = score[i] // 4
                            score[i] -= lost
                            pops.append((f, px, py, f"-{lost}", i))
                            stun[i] = int(1.6 * FPS)
                            events.append((f, i, "bad", "crash"))
                            sx, sy = STARTS[i]
                            p.x, p.y, p.nx, p.ny, p.prog = sx, sy, sx, sy, 0.0
                        break
            leader = max(range(4), key=lambda k: (score[k], -k))
            if lead_hist and leader != lead_hist[-1] and score[leader] > 0:
                events.append((f, leader, "cheer", None))
            lead_hist.append(leader)
            states.append({"wall": wall, "coins": dict(coins), "gems": set(gems),
                           "players": [(p.pos, p.dir, stun[i], power[i]) for i, p in enumerate(players)],
                           "monsters": [(mv.pos, mv.dir, m_scared[m], m_release[m] > 0 or m_home[m] > 0) for m, mv in enumerate(monsters)],
                           "score": list(score), "pops": [pp for pp in pops if f - pp[0] < 25], "t": t})
        order = sorted(range(4), key=lambda k: (-score[k], rng.random()))
        stats = [f"{score[i]} COINS" for i in range(4)]
        changes = sum(1 for a, b in zip(lead_hist, lead_hist[1:]) if a != b)
        tie = score[order[0]] == score[order[1]]
        for _ in range(int(0.4 * FPS)):
            states.append(states[-1])
        return SimResult(states, events, order, stats, slow=(frames - 40, frames), finish_text="TIME!",
                         meta={"changes": changes, "tie": tie, "margin": score[order[0]] - score[order[1]],
                               "late_lead": lead_hist[-6 * FPS] != order[0]})

    def _danger(self, monsters, m_scared, m_release, wall):
        danger = {}
        for m, mv in enumerate(monsters):
            if m_release[m] > 0 or m_scared[m]:
                continue
            dist = bfs(wall, (mv.nx, mv.ny))
            for c, d in dist.items():
                if d <= 4:
                    danger[c] = danger.get(c, 0) + (5 - d) * 6
        return danger

    def _player_step(self, i, p, players, monsters, m_scared, m_release, f, coins, gems, power, wall, rng):
        careless = rng.random() < 0.12
        danger = {} if careless else self._danger(monsters, m_scared, m_release, wall)
        src = (p.x, p.y)
        dist, first = {src: 0}, {src: None}
        heap = [(0, 0, src)]
        cnt = 0
        while heap:
            d, _, c = heapq.heappop(heap)
            if d > dist.get(c, 1e9):
                continue
            for n in neighbors(wall, *c):
                nd = d + 1 + danger.get(n, 0) + rng.random() * 0.3
                if nd < dist.get(n, 1e9):
                    dist[n] = nd
                    first[n] = n if c == src else first[c]
                    cnt += 1
                    heapq.heappush(heap, (nd, cnt, n))
        best, best_c = -1e9, None
        near_threat = any(danger.get(n, 0) > 12 for n in [src] + list(neighbors(wall, *src)))
        for c, d in dist.items():
            if c == src:
                continue
            v = 0.0
            if c in coins:
                v += coins[c]
                # andere Spieler sind naeher dran -> weniger attraktiv
                v *= 0.7 if any(j != i and abs(q.x - c[0]) + abs(q.y - c[1]) < d * 0.5 for j, q in enumerate(players)) else 1.0
            if c in gems:
                v += 8 if near_threat else 1.5
            if power[i]:
                for m, mv in enumerate(monsters):
                    if m_scared[m] and (mv.x, mv.y) == c:
                        v += 10
            if v <= 0:
                continue
            s = v / (d + 1.5) ** 1.3
            if s > best:
                best, best_c = s, c
        if best_c is None:
            nb = list(neighbors(wall, *src))
            return rng.choice(nb) if nb else None
        return first[best_c]

    def _monster_step(self, mv, players, stun, scared, wall, rng):
        nb = list(neighbors(wall, mv.x, mv.y))
        back = (mv.x - mv.dir[0], mv.y - mv.dir[1])
        if len(nb) > 1 and back in nb:
            nb.remove(back)
        targets = [(p.x, p.y) for i, p in enumerate(players) if not stun[i]]
        if not targets or rng.random() < 0.22:
            return rng.choice(nb)
        dist_cache = {n: bfs(wall, n) for n in nb}

        def d_to_nearest(n):
            return min(dist_cache[n].get(tg, 99) for tg in targets)
        if scared:
            return max(nb, key=d_to_nearest)
        return min(nb, key=d_to_nearest)

    def exciting(self, res):
        m = res.meta
        ok = not m["tie"] and m["margin"] <= 5 and m["changes"] >= 3 and res.seconds >= 30
        return ok, f"abstand={m['margin']} fuehrungswechsel={m['changes']}"

    def alive(self, st):
        return [True] * 4

    def values(self, st):
        return [str(s) for s in st["score"]]

    def status(self, st, f):
        left = max(0, GAME_S - int(st["t"]))
        return f"TIME {left // 60}:{left % 60:02d}"

    def draw(self, img, st, f, t):
        d = ImageDraw.Draw(img)
        wall = st["wall"]
        wc, we = (52, 40, 110), (120, 100, 230)
        for y in range(MR):
            for x in range(MC):
                if wall[y][x]:
                    px, py = MX0 + x * CELL, MY0 + y * CELL
                    d.rectangle([px, py, px + CELL - 1, py + CELL - 1], fill=wc)
                    if y == 0 or not wall[y - 1][x]:
                        d.line([(px, py), (px + CELL - 1, py)], fill=we)
                    if y == MR - 1 or not wall[y + 1][x]:
                        d.line([(px, py + CELL - 1), (px + CELL - 1, py + CELL - 1)], fill=darken(we, 0.3))
                    if x == 0 or not wall[y][x - 1]:
                        d.line([(px, py), (px, py + CELL - 1)], fill=we)
                    if x == MC - 1 or not wall[y][x + 1]:
                        d.line([(px + CELL - 1, py), (px + CELL - 1, py + CELL - 1)], fill=darken(we, 0.3))
        for (x, y), v in st["coins"].items():
            cx, cy = MX0 + x * CELL + CELL // 2, MY0 + y * CELL + CELL // 2
            if v == 1:
                d.rectangle([cx - 1, cy - 1, cx, cy], fill=GOLD)
            else:
                d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=GOLD, outline=darken(GOLD, 0.4))
                d.point((cx - 1, cy - 1), fill=WHITE)
        for (x, y) in st["gems"]:
            cx, cy = MX0 + x * CELL + CELL // 2, MY0 + y * CELL + CELL // 2
            r = 4 if (f // 5) % 2 else 3
            d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=(120, 240, 255), outline=WHITE)
        for (pos, dr, scared, home) in st["monsters"]:
            if home:
                continue
            self._slime(d, pos, dr, scared, f)
        for i, (pos, dr, stun, power) in enumerate(st["players"]):
            if stun and (f // 3) % 2:
                continue
            c = CHARACTERS[i]
            cx = MX0 + pos[0] * CELL + CELL / 2
            cy = MY0 + pos[1] * CELL + CELL / 2
            col = c["color"]
            if power and (f // 2) % 2:
                col = WHITE
            if power:
                d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], outline=GOLD)
            d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=INK)
            d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=col)
            d.point((cx - 2, cy - 2), fill=lighten(col, 0.6))
            ex, ey = dr if dr != (0, 0) else (0, 1)
            for s in (-1, 1):
                ox = cx + ex * 2 + (s * 2 if ey else 0)
                oy = cy + ey * 2 + (s * 2 if ex else 0) - 1
                d.rectangle([ox - 1, oy - 1, ox, oy], fill=WHITE)
                d.point((ox + (ex > 0) - (ex < 0) * 0, oy), fill=INK)
            draw_text(img, (int(cx), int(cy) - 13), str(i + 1), c["color"], center=True, shadow=INK)
        for (f0, px, py, txt, i) in st["pops"]:
            k = f - f0
            cx = MX0 + px * CELL + CELL / 2
            cy = MY0 + py * CELL - k * 0.8
            col = (255, 90, 90) if txt.startswith("-") else GOLD
            draw_text(img, (int(cx), int(cy) - 6), txt, col, center=True, shadow=INK)

    def _slime(self, d, pos, dr, scared, f):
        cx = MX0 + pos[0] * CELL + CELL / 2
        cy = MY0 + pos[1] * CELL + CELL / 2
        wob = math.sin(f * 0.5 + pos[0]) * 1
        col = SLIME if not scared else ((200, 200, 255) if (f // 4) % 2 or scared > 45 else WHITE)
        d.ellipse([cx - 5 - wob, cy - 4 + wob, cx + 5 + wob, cy + 5], fill=INK)
        d.ellipse([cx - 4 - wob, cy - 3 + wob, cx + 4 + wob, cy + 4], fill=col)
        d.rectangle([cx - 5, cy + 2, cx + 5, cy + 5], fill=INK)
        d.rectangle([cx - 4, cy + 2, cx + 4, cy + 4], fill=col)
        for k in range(-4, 5, 3):
            d.point((cx + k, cy + 5), fill=col)
        if scared:
            d.point((cx - 2, cy - 1), fill=INK)
            d.point((cx + 2, cy - 1), fill=INK)
            d.line([(cx - 2, cy + 2), (cx - 1, cy + 1), (cx, cy + 2), (cx + 1, cy + 1), (cx + 2, cy + 2)], fill=INK)
        else:
            d.line([(cx - 3, cy - 2), (cx - 1, cy - 1)], fill=INK)
            d.line([(cx + 3, cy - 2), (cx + 1, cy - 1)], fill=INK)
            d.rectangle([cx - 2, cy, cx - 1, cy + 1], fill=(255, 60, 60))
            d.rectangle([cx + 1, cy, cx + 2, cy + 1], fill=(255, 60, 60))


if __name__ == "__main__":
    from partykit import run_cli
    run_cli(CoinMaze)
