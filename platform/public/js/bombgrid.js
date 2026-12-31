// BOMB GRID – gemeinsame Spiellogik (Server rechnet, Browser zeichnet).
// Bomben legen, Kisten sprengen, Extras sammeln, Gegner einkesseln. Wer zuletzt steht, gewinnt.
// Ab 0:45 schliesst sich das Feld von aussen. Portiert aus scripts/party/games/bombgrid.py.
import { rng } from "./sumo.js";

export const FPS = 30;
export const GC = 13, GR = 19, CELL = 13, GX0 = 5, GY0 = 24;
export const STARTS = [[1, GR - 2], [GC - 2, 1], [1, 1], [GC - 2, GR - 2]];
export const DIRS = [[0, -1], [1, 0], [0, 1], [-1, 0]];   // hoch, rechts, runter, links (wie Steuerkreuz)
export const FUSE = Math.round(2.4 * FPS), FLAME = Math.round(0.5 * FPS);
export const SUDDEN = 45, MAX_SECONDS = 100;
export const EMPTY = 0, PILLAR = 1, CRATE = 2, CLOSED = 3;
export const ITEMS = ["bomb", "fire", "speed"];
const GRACE = Math.round(0.3 * FPS);
const BOMB_BUFFER = Math.round(0.35 * FPS);   // spaete Tipps (Netz-Verzoegerung) biegen noch an der gesehenen Ecke ab

function spiral() {
  const order = [];
  let x0 = 1, y0 = 1, x1 = GC - 2, y1 = GR - 2;
  while (x0 <= x1 && y0 <= y1) {
    for (let x = x0; x <= x1; x++) order.push([x, y0]);
    for (let y = y0 + 1; y <= y1; y++) order.push([x1, y]);
    if (y1 > y0) for (let x = x1 - 1; x >= x0; x--) order.push([x, y1]);
    if (x1 > x0) for (let y = y1 - 1; y > y0; y--) order.push([x0, y]);
    x0++; y0++; x1--; y1--;
  }
  return order;
}
const SPIRAL = spiral();
const ck = (x, y) => y * GC + x;

export class BombGame {
  constructor(seed, bots) {
    const R = this.r = rng(seed);
    this.bots = bots;
    this.f = 0;
    this.events = [];
    this.over = false;
    this.ranking = null;
    this.outOrder = [];
    const g = this.grid = Array.from({ length: GR }, () => Array(GC).fill(EMPTY));
    const safe = new Set();
    for (const [sx, sy] of STARTS) for (const [dx, dy] of [[0, 0], ...DIRS, [2, 0], [-2, 0], [0, 2], [0, -2]]) safe.add(ck(sx + dx, sy + dy));
    for (let y = 0; y < GR; y++) for (let x = 0; x < GC; x++) {
      if (x === 0 || x === GC - 1 || y === 0 || y === GR - 1 || (x % 2 === 0 && y % 2 === 0)) g[y][x] = PILLAR;
      else if (!safe.has(ck(x, y)) && R.random() < 0.5) g[y][x] = CRATE;
    }
    for (let y = 0; y < GR; y++) for (let x = (GC >> 1) + 1; x < GC; x++) g[y][x] = g[y][GC - 1 - x];
    for (let y = (GR >> 1) + 1; y < GR; y++) for (let x = 0; x < GC; x++) g[y][x] = g[GR - 1 - y][x];
    this.crateItems = new Map();
    for (let y = 0; y < GR; y++) for (let x = 0; x < GC; x++) {
      if (g[y][x] === CRATE && R.random() < 0.32) this.crateItems.set(ck(x, y), ["bomb", "fire", "fire", "speed"][Math.floor(R.random() * 4)]);
    }
    this.items = new Map();
    this.bombs = [];
    this.flames = new Map();   // Feld -> {end, owner}
    this.closedK = 0;
    this.pl = STARTS.map(([x, y], i) => ({
      i, x, y, nx: x, ny: y, prog: 0, speed: 3.8, bombs: 1, fire: 2, alive: true, think: 0, d: 2,
      want: -1, bombReq: 0, trail: [], outAt: 0, kills: 0,
    }));
    this.gridDirty = true;
  }

  get t() { return this.f / FPS; }
  px(p) { return p.x + (p.nx - p.x) * p.prog; }
  py(p) { return p.y + (p.ny - p.y) * p.prog; }
  tile(p) { return [Math.round(this.px(p)), Math.round(this.py(p))]; }
  bombAt(x, y) { return this.bombs.some((b) => b.x === x && b.y === y); }
  walkable(x, y, bombs = this.bombs) { return x >= 0 && x < GC && y >= 0 && y < GR && this.grid[y][x] === EMPTY && !bombs.some((b) => b.x === x && b.y === y); }

  // Mensch: {d: 0..3 Richtung halten, -1 = loslassen}, {b: 1} = Bombe legen
  input(i, m) {
    const p = this.pl[i];
    if (!p || !p.alive) return;
    if (m.d !== undefined) {
      const d = Number(m.d);
      if (d === -1) p.want = -1;
      else if (Number.isInteger(d) && d >= 0 && d < 4) {
        p.want = d;
        const moving = p.nx !== p.x || p.ny !== p.y;
        if (moving && d === (p.d + 2) % 4) {   // umdrehen geht sofort
          [p.x, p.nx] = [p.nx, p.x]; [p.y, p.ny] = [p.ny, p.y]; p.prog = 1 - p.prog; p.d = d;
        } else if (moving && d !== p.d) this.lateTurn(p, d);
      }
    }
    if (m.b) p.bombReq = this.f + BOMB_BUFFER;   // Druck bleibt kurz gemerkt (z. B. wenn gerade keine Bombe frei ist)
  }

  lateTurn(p, d) {
    const [dx, dy] = DIRS[d];
    let done = p.prog;
    for (let k = p.trail.length - 1; k >= 0; k--) {
      const c = p.trail[k];
      if (this.f - c.f > GRACE || done >= 1) return;
      if (this.walkable(c.x + dx, c.y + dy)) {
        p.x = c.x; p.y = c.y; p.nx = c.x + dx; p.ny = c.y + dy; p.prog = done; p.d = d;
        p.trail.length = k;
        return;
      }
      done += 1;
    }
  }

  blast(x, y, fire) {
    const cells = [[x, y]];
    for (const [dx, dy] of DIRS) {
      for (let k = 1; k <= fire; k++) {
        const cx = x + dx * k, cy = y + dy * k, g = this.grid[cy][cx];
        if (g === PILLAR || g === CLOSED) break;
        cells.push([cx, cy]);
        if (g === CRATE) break;
      }
    }
    return cells;
  }

  placeBomb(p) {
    const [x, y] = this.tile(p);
    if (p.bombs <= 0 || this.bombAt(x, y) || this.grid[y][x] !== EMPTY) return false;
    this.bombs.push({ x, y, t: this.f, owner: p.i, fire: p.fire });
    p.bombs--;
    this.events.push(["fuse", p.i]);
    return true;
  }

  kill(p, killer) {
    p.alive = false; p.outAt = this.f; this.outOrder.push(p.i);
    if (killer != null && killer !== p.i) this.pl[killer].kills++;
    this.events.push(["out", p.i, killer ?? -1]);
  }

  step() {
    if (this.over) return;
    this.events = [];
    const f = this.f, R = this.r;
    if (this.t >= SUDDEN && f % 4 === 0 && this.closedK < SPIRAL.length) {   // Feld schliesst sich
      const [cx, cy] = SPIRAL[this.closedK++];
      if (this.grid[cy][cx] !== PILLAR) {
        this.grid[cy][cx] = CLOSED; this.gridDirty = true;
        this.items.delete(ck(cx, cy));
        this.bombs = this.bombs.filter((b) => b.x !== cx || b.y !== cy);
        for (const p of this.pl) { const [tx, ty] = this.tile(p); if (p.alive && tx === cx && ty === cy) this.kill(p, null); }
        this.events.push(["drop", cx, cy]);
      }
    }
    const exploding = this.bombs.filter((b) => f - b.t >= FUSE);
    while (exploding.length) {
      const b = exploding.pop();
      if (!this.bombs.includes(b)) continue;
      this.bombs.splice(this.bombs.indexOf(b), 1);
      this.pl[b.owner].bombs++;
      this.events.push(["boom", b.x, b.y]);
      for (const [cx, cy] of this.blast(b.x, b.y, b.fire)) {
        const k = ck(cx, cy);
        this.flames.set(k, { end: f + FLAME, owner: b.owner });
        if (this.grid[cy][cx] === CRATE) {
          this.grid[cy][cx] = EMPTY; this.gridDirty = true;
          if (this.crateItems.has(k)) { this.items.set(k, this.crateItems.get(k)); this.crateItems.delete(k); }
        } else if (this.items.has(k)) this.items.delete(k);
        for (const ob of this.bombs) if (ob.x === cx && ob.y === cy && !exploding.includes(ob)) { ob.t = f - FUSE; exploding.push(ob); }
      }
    }
    for (const [k, v] of this.flames) if (v.end <= f) this.flames.delete(k);
    for (const p of this.pl) {
      if (!p.alive) continue;
      const [tx, ty] = this.tile(p), fl = this.flames.get(ck(tx, ty));
      if (fl) this.kill(p, fl.owner);
    }
    const danger = this.danger(this.bombs);
    for (const p of this.pl) {
      if (!p.alive) continue;
      const bot = this.bots[p.i];
      if (!bot && p.bombReq) { if (this.placeBomb(p) || f >= p.bombReq) p.bombReq = 0; }
      if (p.prog === 0 && p.nx === p.x && p.ny === p.y) this.atCell(p, danger);
      if (p.nx !== p.x || p.ny !== p.y) {
        if (!this.walkable(p.nx, p.ny) && p.prog < 0.5) { p.nx = p.x; p.ny = p.y; p.prog = 0; }
        else {
          p.prog += p.speed / FPS;
          if (p.prog >= 1) {
            const over = p.prog - 1;
            p.x = p.nx; p.y = p.ny; p.prog = 0;
            p.trail.push({ x: p.x, y: p.y, f: this.f });
            if (p.trail.length > 3) p.trail.shift();
            this.atCell(p, danger);
            if (p.nx !== p.x || p.ny !== p.y) p.prog = Math.min(0.9, over);
          }
        }
      }
    }
    void R;
    this.f++;
    const alive = this.pl.filter((p) => p.alive).length;
    if (alive <= 1 || this.f >= MAX_SECONDS * FPS) this.finish();
  }

  // auf einem Feld angekommen: Extra einsammeln, dann naechsten Schritt waehlen
  atCell(p, danger) {
    const k = ck(p.x, p.y);
    if (this.items.has(k)) {
      const kind = this.items.get(k);
      this.items.delete(k);
      if (kind === "bomb") p.bombs++; else if (kind === "fire") p.fire++; else p.speed = Math.min(6.6, p.speed + 0.7);
      this.events.push(["item", p.i, kind, p.x, p.y]);
    }
    if (this.bots[p.i]) {
      if (p.think > 0) { p.think--; return; }
      this.decide(p, danger);
      return;
    }
    // Mensch: gehaltene Richtung nehmen; ist dort Wand, aber geradeaus frei, laeuft man weiter
    // und biegt an der naechsten Oeffnung ab (frueh druecken klappt also immer).
    const d = p.want;
    if (d < 0) return;
    const wasMoving = p.trail.length && p.trail[p.trail.length - 1].f === this.f;
    const nx = p.x + DIRS[d][0], ny = p.y + DIRS[d][1];
    if (this.walkable(nx, ny)) { p.d = d; p.nx = nx; p.ny = ny; return; }
    const sx = p.x + DIRS[p.d][0], sy = p.y + DIRS[p.d][1];
    if (wasMoving && d !== (p.d + 2) % 4 && this.walkable(sx, sy)) { p.nx = sx; p.ny = sy; return; }
    if (!wasMoving) p.d = d;
  }

  danger(bombs) {
    const dz = new Map();
    for (const k of this.flames.keys()) dz.set(k, 0);
    for (const b of bombs) {
      const left = FUSE - (this.f - b.t);
      for (const [x, y] of this.blast(b.x, b.y, b.fire)) dz.set(ck(x, y), Math.min(dz.get(ck(x, y)) ?? 999, left));
    }
    return dz;
  }

  bfs(src, bombs, avoid, limit = 40) {
    const dist = new Map([[ck(...src), 0]]), first = new Map([[ck(...src), null]]), q = [src];
    for (let h = 0; h < q.length; h++) {
      const c = q[h], dc = dist.get(ck(...c));
      if (dc >= limit) continue;
      for (const [dx, dy] of DIRS) {
        const n = [c[0] + dx, c[1] + dy], nk = ck(...n);
        if (dist.has(nk) || !this.walkable(n[0], n[1], bombs)) continue;
        if (avoid && avoid.has(nk) && avoid.get(nk) <= (dc + 1) * 9 + 6) continue;
        dist.set(nk, dc + 1);
        first.set(nk, h === 0 ? n : first.get(ck(...c)));
        q.push(n);
      }
    }
    return [dist, first];
  }

  go(p, n) { if (n) { p.d = DIRS.findIndex(([dx, dy]) => dx === n[0] - p.x && dy === n[1] - p.y); p.nx = n[0]; p.ny = n[1]; } }

  // ---- Bots: Gefahrenfelder erkennen, Bomben nur mit Fluchtweg, Extras holen, spaeter Gegner jagen
  decide(p, danger) {
    const R = this.r, f = this.f, skill = this.bots[p.i].skill, src = [p.x, p.y], sk = ck(p.x, p.y);
    p.think = R.int(1, 4);
    const sloppy = R.random() < (0.04 + this.t * 0.002) * (1.8 - 1.2 * skill);
    const react = R.int(4, 18) + Math.round((1 - skill) * 8);
    const seen = this.bombs.filter((b) => b.owner === p.i || f - b.t >= react);
    const dng = seen.length !== this.bombs.length ? this.danger(seen) : danger;
    if (sloppy && dng.has(sk)) { p.think = R.int(4, 10); return; }
    if (dng.has(sk)) {
      p.think = 0;
      const av = new Map([...dng].filter(([, v]) => v < 40));
      const [dist, first] = this.bfs(src, this.bombs, av);
      const safe = [...dist.keys()].filter((k) => !dng.has(k) && k !== sk);
      if (safe.length) { const tgt = safe.reduce((a, b) => (dist.get(b) < dist.get(a) ? b : a)); this.go(p, first.get(tgt)); }
      return;
    }
    const enemies = this.pl.filter((q) => q.alive && q !== p);
    const nearCrate = DIRS.some(([dx, dy]) => this.grid[p.y + dy][p.x + dx] === CRATE);
    const blast = this.blast(p.x, p.y, p.fire), bset = new Set(blast.map(([x, y]) => ck(x, y)));
    const enemyHit = enemies.some((q) => bset.has(ck(...this.tile(q))) || Math.abs(q.x - p.x) + Math.abs(q.y - p.y) <= 2);
    if (p.bombs > 0 && (nearCrate || enemyHit) && R.random() < 0.85) {
      const nd = new Map(dng);
      for (const k of bset) nd.set(k, Math.min(nd.get(k) ?? 999, FUSE));
      const fake = [...this.bombs, { x: p.x, y: p.y }];
      const [dist, first] = this.bfs(src, fake, dng, 8);
      const margin = sloppy ? -14 : 12;
      const escape = [...dist.keys()].filter((k) => !nd.has(k) && dist.get(k) * FPS / p.speed < FUSE - margin);
      if (escape.length && this.placeBomb(p)) {
        const tgt = escape.reduce((a, b) => (dist.get(b) < dist.get(a) ? b : a));
        this.go(p, first.get(tgt));
        p.think = 0;
        return;
      }
    }
    const [dist, first] = this.bfs(src, this.bombs, dng);
    const aggressive = this.t > 7;
    let best = -1e9, bestK = null;
    for (const [k, dd] of dist) {
      if (k === sk || dng.has(k)) continue;
      const x = k % GC, y = (k / GC) | 0;
      let v = this.items.has(k) ? 6 : 0;
      v += DIRS.filter(([dx, dy]) => this.grid[y + dy][x + dx] === CRATE).length * 1.5;
      for (const q of enemies) {
        const ed = Math.abs(q.x - x) + Math.abs(q.y - y);
        if (ed <= p.fire && (q.x === x || q.y === y)) v += aggressive ? 4 * (0.5 + skill) : 1;
        else if (aggressive) v += Math.max(0, 6 - ed) * 0.3;
      }
      if (this.t > SUDDEN - 3) v += Math.max(0, 6 - Math.abs(x - (GC >> 1)) - Math.abs(y - (GR >> 1))) * 1.2;
      v -= dd * 0.35;
      v += R.random() * 0.8;
      if (v > best) { best = v; bestK = k; }
    }
    if (bestK != null && first.get(bestK)) {
      const n = first.get(bestK);
      if (!dng.has(ck(...n))) this.go(p, n);
    }
  }

  finish() {
    const alive = this.pl.filter((p) => p.alive).sort((a, b) => b.kills - a.kills || a.i - b.i).map((p) => p.i);
    const order = [...this.outOrder];
    const winner = alive.length ? alive[0] : order.pop();
    this.ranking = [winner, ...alive.slice(1), ...order.reverse()];
    this.over = true;
  }

  stats() {
    return this.pl.map((p) => (p.alive ? `SURVIVED ${p.kills}KO` : `OUT ${Math.floor(p.outAt / FPS / 60)}:${String(Math.floor(p.outAt / FPS) % 60).padStart(2, "0")}`));
  }

  snapshot() {
    const out = {
      f: this.f,
      p: this.pl.map((p) => [Math.round(this.px(p) * 100), Math.round(this.py(p) * 100), p.d, p.alive ? 1 : 0, p.bombs, p.fire, Math.round(p.speed * 10)]),
      b: this.bombs.map((b) => [b.x, b.y, this.f - b.t, b.owner]),
      l: [...this.flames].map(([k, v]) => [k % GC, (k / GC) | 0, v.end - this.f]),
      i: [...this.items].map(([k, v]) => [k % GC, (k / GC) | 0, ITEMS.indexOf(v)]),
      e: this.events,
    };
    if (this.gridDirty || this.f % 90 === 0) { out.g = this.grid.map((r) => r.join("")).join(""); this.gridDirty = false; }
    return out;
  }
}
