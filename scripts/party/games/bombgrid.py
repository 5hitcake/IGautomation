# ruff: noqa: E501
"""BOMB GRID: Bomben legen, Kisten sprengen, Extras sammeln, Gegner einkesseln.
Wer zuletzt steht, gewinnt. Ab 28 s schliesst sich das Feld von aussen.

Bots erkennen Gefahrenfelder (Explosionsradius aller Bomben), legen nur Bomben, wenn sie
einen Fluchtweg haben, holen Extras und jagen spaeter gezielt Gegner. Unter Stress
verschaetzen sie sich manchmal beim Fluchtweg.
"""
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

GC, GR = 13, 19
CELL = 13
GX0 = (180 - GC * CELL) // 2
GY0 = FIELD_Y0 + 4
STARTS = [(1, GR - 2), (GC - 2, 1), (1, 1), (GC - 2, GR - 2)]
DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
FUSE = int(2.4 * FPS)
FLAME = int(0.5 * FPS)
SUDDEN = 28
EMPTY, PILLAR, CRATE, CLOSED = 0, 1, 2, 3


def spiral():
    """Felder von aussen nach innen (fuer den Schluss-Einsturz)."""
    order = []
    x0, y0, x1, y1 = 1, 1, GC - 2, GR - 2
    while x0 <= x1 and y0 <= y1:
        order += [(x, y0) for x in range(x0, x1 + 1)]
        order += [(x1, y) for y in range(y0 + 1, y1 + 1)]
        if y1 > y0:
            order += [(x, y1) for x in range(x1 - 1, x0 - 1, -1)]
        if x1 > x0:
            order += [(x0, y) for y in range(y1 - 1, y0, -1)]
        x0, y0, x1, y1 = x0 + 1, y0 + 1, x1 - 1, y1 - 1
    return order


SPIRAL = spiral()


class Player:
    def __init__(self, i):
        self.i = i
        self.x, self.y = STARTS[i]
        self.nx, self.ny = self.x, self.y
        self.prog = 0.0
        self.speed = 3.8
        self.bombs = 1
        self.fire = 2
        self.alive = True
        self.think = 0
        self.dir = (0, 1)

    @property
    def pos(self):
        return (self.x + (self.nx - self.x) * self.prog, self.y + (self.ny - self.y) * self.prog)

    @property
    def tile(self):
        px, py = self.pos
        return (round(px), round(py))


class BombGrid:
    NO = 5
    NAME = "BOMB GRID"
    SONG = "bombgrid"   # platform/public/music/bombgrid.mp3 (gleiche Musik wie online)
    RULE = "LAST ONE STANDING WINS"
    MUSIC = {"bpm": 144,
             "bass": ["G2", None, "G2", "A#2", "C3", None, "C3", "D3", "D#3", None, "D3", "C3", "A#2", None, "A2", "F#2"],
             "lead": ["G5", None, "D5", "G5", "A#5", "A5", "G5", None, "F5", None, "D#5", "F5", "G5", None, "D5", None,
                      "D#5", None, "C5", "D#5", "G5", "F5", "D#5", None, "D5", "F#5", "A5", "C6", "A#5", None, "A5", None]}

    def simulate(self, seed):
        rng = random.Random(seed)
        self._bomb_kos = 0
        grid = [[EMPTY] * GC for _ in range(GR)]
        items = {}
        safe_zone = set()
        for sx, sy in STARTS:
            for dx, dy in [(0, 0)] + DIRS + [(2, 0), (-2, 0), (0, 2), (0, -2)]:
                safe_zone.add((sx + dx, sy + dy))
        for y in range(GR):
            for x in range(GC):
                if x in (0, GC - 1) or y in (0, GR - 1) or (x % 2 == 0 and y % 2 == 0):
                    grid[y][x] = PILLAR
                elif (x, y) not in safe_zone and rng.random() < 0.5:
                    grid[y][x] = CRATE
        # symmetrisch spiegeln (fair)
        for y in range(GR):
            for x in range(GC // 2 + 1, GC):
                grid[y][x] = grid[y][GC - 1 - x]
        for y in range(GR // 2 + 1, GR):
            for x in range(GC):
                grid[y][x] = grid[GR - 1 - y][x]
        crate_items = {}
        for y in range(GR):
            for x in range(GC):
                if grid[y][x] == CRATE and rng.random() < 0.32:
                    crate_items[(x, y)] = rng.choice(["bomb", "fire", "fire", "speed"])
        players = [Player(i) for i in range(4)]
        bombs = []      # dict(x, y, t, owner, fire)
        flames = {}     # (x,y) -> (end_frame, owner)
        states, events, out_order, out_frames = [], [], [], {}
        fx = []         # (frame, x, y, text, col)
        closed_k = 0
        f = 0
        while f < 70 * FPS and sum(p.alive for p in players) > 1:
            t = f / FPS
            # Schluss-Einsturz
            if t >= SUDDEN and f % 4 == 0 and closed_k < len(SPIRAL):
                cx, cy = SPIRAL[closed_k]
                closed_k += 1
                if grid[cy][cx] != PILLAR:
                    grid[cy][cx] = CLOSED
                    items.pop((cx, cy), None)
                    bombs = [b for b in bombs if (b["x"], b["y"]) != (cx, cy)]
                    for p in players:
                        if p.alive and p.tile == (cx, cy):
                            self._kill(p, None, f, players, out_order, out_frames, events)
                    events.append((f, None, None, "drop"))
            # Bomben ticken
            exploding = [b for b in bombs if f - b["t"] >= FUSE]
            while exploding:
                b = exploding.pop()
                if b not in bombs:
                    continue
                bombs.remove(b)
                players[b["owner"]].bombs += 1
                events.append((f, None, None, "boom"))
                for cx, cy in self._blast(grid, b["x"], b["y"], b["fire"]):
                    flames[(cx, cy)] = (f + FLAME, b["owner"])
                    if grid[cy][cx] == CRATE:
                        grid[cy][cx] = EMPTY
                        if (cx, cy) in crate_items:
                            items[(cx, cy)] = crate_items.pop((cx, cy))
                    elif (cx, cy) in items and f - b["t"] > 0:
                        items.pop((cx, cy))
                    for ob in bombs:   # Kettenreaktion
                        if (ob["x"], ob["y"]) == (cx, cy) and ob not in exploding:
                            ob["t"] = f - FUSE
                            exploding.append(ob)
            flames = {k: v for k, v in flames.items() if v[0] > f}
            # Treffer
            for p in players:
                if p.alive and p.tile in flames:
                    killer = flames[p.tile][1]
                    self._kill(p, killer, f, players, out_order, out_frames, events)
            # Knappes Entkommen
            for p in players:
                if p.alive and f % 6 == 0:
                    tx, ty = p.tile
                    if any((tx + dx, ty + dy) in flames for dx, dy in DIRS) and rng.random() < 0.15:
                        events.append((f, p.i, "bad", None))
            # Bewegung / Entscheidungen
            danger = self._danger(grid, bombs, flames, f)
            for p in players:
                if not p.alive:
                    continue
                if p.prog == 0.0:
                    c = (p.x, p.y)
                    if c in items:
                        kind = items.pop(c)
                        if kind == "bomb":
                            p.bombs += 1
                        elif kind == "fire":
                            p.fire += 1
                        else:
                            p.speed += 0.7
                        fx.append((f, p.x, p.y, {"bomb": "+BOMB", "fire": "+FIRE", "speed": "+SPEED"}[kind], CHARACTERS[p.i]["light"]))
                        events.append((f, p.i, "cheer", "power"))
                    if p.think > 0:
                        p.think -= 1
                    else:
                        self._decide(p, players, grid, bombs, flames, danger, items, f, rng, events)
                if (p.nx, p.ny) != (p.x, p.y):
                    if grid[p.ny][p.nx] != EMPTY or any((b["x"], b["y"]) == (p.nx, p.ny) for b in bombs):
                        p.nx, p.ny, p.prog = p.x, p.y, 0.0
                    else:
                        p.prog += p.speed / FPS
                        if p.prog >= 1.0:
                            p.x, p.y, p.prog = p.nx, p.ny, 0.0
            states.append({"grid": [row[:] for row in grid], "items": dict(items),
                           "bombs": [(b["x"], b["y"], f - b["t"], b["owner"]) for b in bombs],
                           "flames": dict(flames), "players": [(p.pos, p.dir, p.alive, p.bombs, p.fire) for p in players],
                           "alive": [p.alive for p in players], "fx": [e for e in fx if f - e[0] < 24], "t": t,
                           "sudden": t >= SUDDEN})
            f += 1
        alive_idx = [p.i for p in players if p.alive]
        draw = len(alive_idx) != 1
        if len(alive_idx) > 1:
            rng.shuffle(alive_idx)
            out_order += alive_idx[1:]
            alive_idx = alive_idx[:1]
        winner = alive_idx[0] if alive_idx else out_order.pop()
        ranking = [winner] + out_order[::-1]
        stats = []
        for i in range(4):
            if i in out_frames and i != winner:
                sec = out_frames[i] / FPS
                stats.append(f"OUT {int(sec // 60)}:{int(sec % 60):02d}")
            else:
                stats.append("SURVIVED")
        last = max(out_frames.values()) if out_frames else len(states) - 1
        for _ in range(int(0.6 * FPS)):
            states.append(states[-1])
        return SimResult(states, events, ranking, stats, slow=(max(0, last - 24), last + 4), finish_text="KO!",
                         meta={"out_frames": out_frames, "draw": draw, "bomb_kos": self._bomb_kos})

    def _kill(self, p, killer, f, players, out_order, out_frames, events):
        if killer is not None:
            self._bomb_kos += 1
        p.alive = False
        out_order.append(p.i)
        out_frames[p.i] = f
        events.append((f, p.i, "out", "out"))
        if killer is not None and killer != p.i and players[killer].alive:
            events.append((f + 3, killer, "smug", None))

    @staticmethod
    def _blast(grid, x, y, fire):
        cells = [(x, y)]
        for dx, dy in DIRS:
            for k in range(1, fire + 1):
                cx, cy = x + dx * k, y + dy * k
                g = grid[cy][cx]
                if g in (PILLAR, CLOSED):
                    break
                cells.append((cx, cy))
                if g == CRATE:
                    break
        return cells

    def _danger(self, grid, bombs, flames, f):
        danger = {c: 0 for c in flames}
        for b in bombs:
            left = FUSE - (f - b["t"])
            for c in self._blast(grid, b["x"], b["y"], b["fire"]):
                danger[c] = min(danger.get(c, 999), left)
        return danger

    def _walkable(self, grid, bombs, c):
        x, y = c
        return grid[y][x] == EMPTY and not any((b["x"], b["y"]) == c for b in bombs)

    def _bfs(self, grid, bombs, src, avoid=None, limit=40):
        dist, first = {src: 0}, {src: None}
        q = [src]
        for c in q:
            if dist[c] >= limit:
                continue
            for dx, dy in DIRS:
                n = (c[0] + dx, c[1] + dy)
                if n in dist or not self._walkable(grid, bombs, n):
                    continue
                if avoid and n in avoid and avoid[n] <= (dist[c] + 1) * 9 + 6:
                    continue
                dist[n] = dist[c] + 1
                first[n] = n if c == src else first[c]
                q.append(n)
        return dist, first

    def _decide(self, p, players, grid, bombs, flames, danger, items, f, rng, events):
        src = (p.x, p.y)
        p.think = rng.randint(1, 4)
        sloppy = rng.random() < 0.04 + f / FPS * 0.002
        # fremde Bomben werden erst nach einer Reaktionszeit wahrgenommen
        react = rng.randint(4, 18)
        seen = [b for b in bombs if b["owner"] == p.i or f - b["t"] >= react]
        dng = self._danger(grid, seen, flames, f) if len(seen) != len(bombs) else dict(danger)
        if sloppy and src in dng:  # traeumt kurz: reagiert verspaetet
            p.think = rng.randint(4, 10)
            return
        if src in dng:
            p.think = 0
            dist, first = self._bfs(grid, bombs, src, avoid={k: v for k, v in dng.items() if v < 40})
            safe = [c for c in dist if c not in dng and c != src]
            if safe:
                tgt = min(safe, key=lambda c: (dist[c], rng.random()))
                self._go(p, first[tgt])
            return
        # Bombe legen?
        enemies = [q for q in players if q.alive and q is not p]
        near_crate = any(grid[p.y + dy][p.x + dx] == CRATE for dx, dy in DIRS)
        blast = set(self._blast(grid, p.x, p.y, p.fire))
        enemy_hit = any(q.tile in blast for q in enemies) or any(abs(q.x - p.x) + abs(q.y - p.y) <= 2 for q in enemies)
        if p.bombs > 0 and (near_crate or enemy_hit) and rng.random() < 0.85:
            nd = dict(dng)
            for c in blast:
                nd[c] = min(nd.get(c, 999), FUSE)
            fake = bombs + [{"x": p.x, "y": p.y}]
            dist, first = self._bfs(grid, fake, src, avoid=dng, limit=8)
            margin = -14 if sloppy else 12   # unaufmerksam: Fluchtweg zu knapp geschaetzt
            escape = [c for c in dist if c not in nd and dist[c] * FPS / p.speed < FUSE - margin]
            if escape:
                bombs.append({"x": p.x, "y": p.y, "t": f, "owner": p.i, "fire": p.fire})
                p.bombs -= 1
                events.append((f, None, None, "fuse"))
                if True:
                    tgt = min(escape, key=lambda c: (dist[c], rng.random()))
                    p.nx, p.ny = first[tgt] if first[tgt] else src
                    p.think = 0
                return
        # Ziel suchen
        dist, first = self._bfs(grid, bombs, src, avoid=dng)
        best, best_c = -1e9, None
        aggressive = f / FPS > 7
        for c, dd in dist.items():
            if c == src or c in dng:
                continue
            v = 0.0
            if c in items:
                v += 6
            v += sum(1 for dx, dy in DIRS if grid[c[1] + dy][c[0] + dx] == CRATE) * 1.5
            for q in enemies:
                ed = abs(q.x - c[0]) + abs(q.y - c[1])
                if ed <= p.fire and (q.x == c[0] or q.y == c[1]):
                    v += 4 if aggressive else 1
                elif aggressive:
                    v += max(0, 6 - ed) * 0.3
            if f / FPS > SUDDEN - 3:
                v += max(0, 6 - abs(c[0] - GC // 2) - abs(c[1] - GR // 2)) * 1.2
            v -= dd * 0.35
            v += rng.random() * 0.8
            if v > best:
                best, best_c = v, c
        if best_c is not None and first.get(best_c):
            nxt = first[best_c]
            if nxt not in dng:
                self._go(p, nxt)

    @staticmethod
    def _go(p, nxt):
        if nxt:
            p.nx, p.ny = nxt
            p.dir = (nxt[0] - p.x, nxt[1] - p.y)

    def exciting(self, res):
        if res.meta["draw"]:
            return False, "unentschieden"
        outs = sorted(res.meta["out_frames"].values())
        sec = res.seconds
        duel = (outs[-1] - outs[-2]) / FPS if len(outs) >= 3 else 0
        kos = res.meta["bomb_kos"]
        ok = 26 <= sec <= 44 and duel >= 3 and outs[0] / FPS > 7 and kos >= 2
        return ok, f"dauer={sec:.1f} duell={duel:.1f} erster_ko={outs[0] / FPS:.1f} bomben_ko={kos}"

    def alive(self, st):
        return st["alive"]

    def values(self, st):
        return [f"B{pl[3]}F{pl[4]}" if pl[2] else "OUT" for pl in st["players"]]

    def status(self, st, f):
        if st["sudden"]:
            return "HURRY!" if (f // 8) % 2 else ""
        left = SUDDEN - int(st["t"])
        return f"0:{left:02d}"

    def draw(self, img, st, f, t):
        d = ImageDraw.Draw(img)
        grid = st["grid"]
        for y in range(GR):
            for x in range(GC):
                px, py = GX0 + x * CELL, GY0 + y * CELL
                g = grid[y][x]
                if g == PILLAR:
                    d.rectangle([px, py, px + CELL - 1, py + CELL - 1], fill=(92, 90, 120))
                    d.line([(px, py), (px + CELL - 1, py)], fill=(150, 148, 180))
                    d.line([(px, py), (px, py + CELL - 1)], fill=(150, 148, 180))
                    d.line([(px, py + CELL - 1), (px + CELL - 1, py + CELL - 1)], fill=(50, 48, 70))
                    d.line([(px + CELL - 1, py), (px + CELL - 1, py + CELL - 1)], fill=(50, 48, 70))
                elif g == CLOSED:
                    d.rectangle([px, py, px + CELL - 1, py + CELL - 1], fill=(120, 30, 40))
                    d.line([(px, py), (px + CELL - 1, py)], fill=(200, 70, 70))
                    d.line([(px + 2, py + 6), (px + CELL - 3, py + 6)], fill=(70, 16, 24))
                else:
                    fl = (34, 74, 70) if (x + y) % 2 else (30, 66, 63)
                    d.rectangle([px, py, px + CELL - 1, py + CELL - 1], fill=fl)
                    if g == CRATE:
                        d.rectangle([px + 1, py + 1, px + CELL - 2, py + CELL - 2], fill=(150, 96, 50))
                        d.rectangle([px + 1, py + 1, px + CELL - 2, py + CELL - 2], outline=(90, 54, 26))
                        d.line([(px + 2, py + 2), (px + CELL - 3, py + CELL - 3)], fill=(110, 68, 34))
                        d.line([(px + CELL - 3, py + 2), (px + 2, py + CELL - 3)], fill=(110, 68, 34))
                        d.line([(px + 2, py + 1), (px + CELL - 3, py + 1)], fill=(196, 140, 80))
        for (x, y), kind in st["items"].items():
            px, py = GX0 + x * CELL, GY0 + y * CELL
            bg = {"bomb": (60, 60, 200), "fire": (220, 90, 30), "speed": (40, 170, 90)}[kind]
            if (f // 6) % 2:
                bg = lighten(bg, 0.25)
            d.rectangle([px + 2, py + 2, px + CELL - 3, py + CELL - 3], fill=bg, outline=WHITE)
            cx, cy = px + CELL // 2, py + CELL // 2
            if kind == "bomb":
                d.ellipse([cx - 2, cy - 1, cx + 2, cy + 3], fill=INK)
                d.point((cx + 2, cy - 2), fill=GOLD)
            elif kind == "fire":
                d.polygon([(cx, cy - 3), (cx + 2, cy + 2), (cx - 2, cy + 2)], fill=GOLD)
                d.point((cx, cy + 1), fill=WHITE)
            else:
                d.line([(cx - 3, cy - 2), (cx - 1, cy), (cx - 3, cy + 2)], fill=WHITE)
                d.line([(cx, cy - 2), (cx + 2, cy), (cx, cy + 2)], fill=WHITE)
        for (x, y, age, owner) in st["bombs"]:
            px, py = GX0 + x * CELL + CELL // 2, GY0 + y * CELL + CELL // 2
            pulse = 1 if (age // max(2, (FUSE - age) // 8)) % 2 else 0
            r = 4 + pulse
            d.ellipse([px - r, py - r + 1, px + r, py + r + 1], fill=INK)
            d.ellipse([px - r + 1, py - r + 2, px + r - 1, py + r], fill=(50, 46, 70))
            d.point((px - 2, py - 1), fill=(150, 150, 190))
            d.rectangle([px - 1, py - r - 1, px + 1, py - r], fill=CHARACTERS[owner]["color"])
            if (age // 2) % 2:
                d.point((px + 1, py - r - 3), fill=GOLD)
                d.point((px + 2, py - r - 2), fill=WHITE)
        for (x, y), (end, owner) in st["flames"].items():
            px, py = GX0 + x * CELL, GY0 + y * CELL
            k = (end - f) / FLAME
            m = int(2 + (1 - k) * 2)
            d.rectangle([px + m - 2, py + m - 2, px + CELL - m + 1, py + CELL - m + 1], fill=(255, 110, 30))
            d.rectangle([px + m, py + m, px + CELL - 1 - m, py + CELL - 1 - m], fill=(255, 220, 80))
            d.rectangle([px + m + 2, py + m + 2, px + CELL - 3 - m, py + CELL - 3 - m], fill=WHITE)
        for i, (pos, dr, alive, _b, _fi) in enumerate(st["players"]):
            if not alive:
                continue
            c = CHARACTERS[i]
            cx = GX0 + pos[0] * CELL + CELL / 2
            cy = GY0 + pos[1] * CELL + CELL / 2
            bob = (f // 4 + i) % 2
            d.ellipse([cx - 5, cy + 3, cx + 5, cy + 6], fill=(16, 40, 38))
            d.ellipse([cx - 6, cy - 6 - bob, cx + 6, cy + 5 - bob], fill=INK)
            d.ellipse([cx - 5, cy - 5 - bob, cx + 5, cy + 4 - bob], fill=c["color"])
            d.point((cx - 3, cy - 3 - bob), fill=lighten(c["color"], 0.6))
            ex, ey = dr
            for s in (-1, 1):
                ox = cx + ex * 2 + (s * 2 if ey or not ex else 0)
                oy = cy - 1 - bob + ey * 1
                d.rectangle([ox - 1, oy - 1, ox, oy + 1], fill=WHITE)
                d.point((ox - (ex < 0), oy), fill=INK)
            draw_text(img, (int(cx), int(cy) - 15 - bob), str(i + 1), c["color"], center=True, shadow=INK)
        for (f0, x, y, txt, col) in st["fx"]:
            k = f - f0
            cx = GX0 + x * CELL + CELL // 2
            cy = GY0 + y * CELL - 8 - k // 2
            draw_text(img, (min(max(cx, 22), 158), cy), txt, col, center=True, shadow=INK)
        _ = darken


if __name__ == "__main__":
    from partykit import run_cli
    run_cli(BombGrid)
