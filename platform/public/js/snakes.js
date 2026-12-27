// LIGHT SNAKES – gemeinsame Spiellogik (Server rechnet, Browser zeichnet).
// Vier Leuchtschlangen ziehen eine Wand hinter sich her. Wer irgendwo anstoesst, ist raus.
// Wer zuletzt faehrt, gewinnt. Spieler lenken mit der Stick-Richtung, BOOST macht kurz schneller.
// Portiert aus scripts/party/games/snakes.py (gleiches Feld, gleiche Bot-Idee).
import { rng } from "./sumo.js";

export const FPS = 30;
export const COLS = 29, ROWS = 40, CELL = 6, GX0 = 3, GY0 = 24;   // groebere Felder als im Reel: am Handy gut zu treffen
export const DIRS = [[0, -1], [1, 0], [0, 1], [-1, 0]];   // hoch, rechts, runter, links
const STARTS = [[7, 32, 0], [21, 7, 2], [5, 15, 1], [23, 25, 3]];
export const DEAD = 9;
export const MAX_SECONDS = 90;
export const BOOST_LEN = Math.round(1.2 * FPS), BOOST_CD = Math.round(5 * FPS), ORB_BOOST = Math.round(2 * FPS);
const BOOST_X = 1.7;

export function speedAt(t) { return 4.5 + t * 0.09; }   // Felder pro Sekunde

export function encodeGrid(g) { let s = ""; for (const v of g) s += String.fromCharCode(48 + v); return s; }
export function decodeGrid(s) { const g = new Uint8Array(COLS * ROWS); for (let i = 0; i < g.length; i++) g[i] = (s.charCodeAt(i) - 48) || 0; return g; }

export class SnakeGame {
  // bots: Array(4) mit null (Mensch) oder {skill: 0..1}
  constructor(seed, bots) {
    this.r = rng(seed);
    this.bots = bots;
    this.f = 0;
    this.events = [];
    this.over = false;
    this.ranking = null;
    this.outOrder = [];
    this.grid = new Uint8Array(COLS * ROWS);
    this.sn = STARTS.map(([x, y, d], i) => ({
      i, x, y, d, alive: true, acc: 0, boost: 0, cd: 2 * FPS, queue: [], len: 1, outAt: 0, boostReq: false,
    }));
    for (const s of this.sn) this.grid[s.y * COLS + s.x] = s.i + 1;
    this.orbs = [];
    this.orbTimer = 3 * FPS;
    this.cells = [];
    this.full = true;
  }

  get t() { return this.f / FPS; }

  // Nachricht vom Browser: {d: 0..3 gewuenschte Richtung, b: 1 = Boost}
  input(i, m) {
    const s = this.sn[i];
    if (!s || !s.alive) return;
    const d = Number(m.d);
    if (Number.isInteger(d) && d >= 0 && d < 4 && s.queue.length < 3) s.queue.push(d);
    if (m.b) s.boostReq = true;
  }

  free(x, y) { return x >= 0 && x < COLS && y >= 0 && y < ROWS && !this.grid[y * COLS + x]; }

  // Zusammenhaengende freie Flaechen (fuer die Bots): Label je Feld + Groesse je Label
  label() {
    const lab = new Int32Array(COLS * ROWS).fill(-1), sizes = [];
    const stack = [];
    for (let k = 0; k < lab.length; k++) {
      if (this.grid[k] || lab[k] >= 0) continue;
      const id = sizes.length;
      let n = 0;
      lab[k] = id; stack.push(k);
      while (stack.length) {
        const c = stack.pop(); n++;
        const x = c % COLS, y = (c / COLS) | 0;
        const nb = [x > 0 ? c - 1 : -1, x < COLS - 1 ? c + 1 : -1, y > 0 ? c - COLS : -1, y < ROWS - 1 ? c + COLS : -1];
        for (const q of nb) if (q >= 0 && !this.grid[q] && lab[q] < 0) { lab[q] = id; stack.push(q); }
      }
      sizes.push(n);
    }
    return { lab, sizes };
  }

  step() {
    if (this.over) return;
    this.events = [];
    const t = this.t, R = this.r;
    if (--this.orbTimer <= 0 && this.orbs.length < 2) {
      for (let k = 0; k < 30; k++) {
        const ox = R.int(3, COLS - 4), oy = R.int(3, ROWS - 4);
        let ok = true;
        for (let dy = -1; dy <= 1 && ok; dy++) for (let dx = -1; dx <= 1; dx++) if (this.grid[(oy + dy) * COLS + ox + dx]) { ok = false; break; }
        if (ok) { this.orbs.push([ox, oy]); break; }
      }
      this.orbTimer = Math.round(R.uniform(3, 5) * FPS);
    }
    const steps = [];
    for (const s of this.sn) {
      steps.push(0);
      if (!s.alive) continue;
      s.cd = Math.max(0, s.cd - 1);
      s.boost = Math.max(0, s.boost - 1);
      if (this.bots[s.i]) this.botBoost(s);
      if (s.boostReq) {
        s.boostReq = false;
        if (s.cd === 0) { s.boost = Math.max(s.boost, BOOST_LEN); s.cd = BOOST_CD; this.events.push(["boost", s.i]); }
      }
      s.acc += speedAt(t) / FPS * (s.boost ? BOOST_X : 1);
      const n = Math.floor(s.acc);
      s.acc -= n;
      steps[s.i] = n;
    }
    const maxS = Math.max(...steps);
    for (let sub = 0; sub < maxS; sub++) {
      const movers = this.sn.filter((s) => s.alive && steps[s.i] > sub);
      if (!movers.length) break;
      const info = movers.some((s) => this.bots[s.i]) ? this.label() : null;
      const next = new Map();
      for (const s of movers) {
        if (this.bots[s.i]) s.d = this.choose(s, info);
        else {
          while (s.queue.length) {
            const nd = s.queue.shift();
            if (nd !== s.d && nd !== (s.d + 2) % 4) { s.d = nd; break; }
          }
        }
        next.set(s.i, [s.x + DIRS[s.d][0], s.y + DIRS[s.d][1]]);
      }
      const crashed = [];
      for (const [i, [nx, ny]] of next) {
        if (!this.free(nx, ny)) crashed.push(i);
        else for (const [j, [mx, my]] of next) if (j !== i && mx === nx && my === ny) { crashed.push(i); break; }
      }
      for (const s of movers) {
        if (crashed.includes(s.i)) continue;
        const [nx, ny] = next.get(s.i);
        s.x = nx; s.y = ny; s.len++;
        this.grid[ny * COLS + nx] = s.i + 1;
        this.cells.push([s.i, nx, ny]);
        const oi = this.orbs.findIndex(([ox, oy]) => ox === nx && oy === ny);
        if (oi >= 0) { this.orbs.splice(oi, 1); s.boost = Math.max(s.boost, ORB_BOOST); this.events.push(["power", s.i]); }
      }
      for (const i of crashed) {
        const s = this.sn[i];
        const [nx, ny] = next.get(i);
        const v = nx >= 0 && nx < COLS && ny >= 0 && ny < ROWS ? this.grid[ny * COLS + nx] : 0;
        this.out(s, v >= 1 && v <= 4 && v - 1 !== i ? v - 1 : -1);
      }
      if (this.sn.filter((s) => s.alive).length <= 1) break;
    }
    this.f++;
    if (this.sn.filter((s) => s.alive).length <= 1 || this.f >= MAX_SECONDS * FPS) this.finish();
  }

  out(s, by) {
    s.alive = false;
    s.outAt = this.f;
    this.outOrder.push(s.i);
    for (let k = 0; k < this.grid.length; k++) if (this.grid[k] === s.i + 1) this.grid[k] = DEAD;
    this.events.push(["out", s.i, by]);
  }

  finish() {
    const alive = this.sn.filter((s) => s.alive).sort((a, b) => b.len - a.len).map((s) => s.i);
    const order = [...this.outOrder, ...alive.slice(1).reverse()];
    const winner = alive.length ? alive[0] : order.pop();
    this.ranking = [winner, ...order.reverse()];
    this.over = true;
  }

  // ---- Bots: freie Flaeche hinter jeder Option, Kugeln, Gegnern den Weg abschneiden
  choose(s, { lab, sizes }) {
    const skill = this.bots[s.i].skill, R = this.r, t = this.t;
    const late = R.random() < (0.002 + t * 0.00035) * (2.4 - 2.4 * skill);
    let best = -1e9, bestD = s.d;
    for (const turn of [0, -1, 1]) {
      const nd = (s.d + turn + 4) % 4;
      const nx = s.x + DIRS[nd][0], ny = s.y + DIRS[nd][1];
      let score;
      if (!this.free(nx, ny)) score = -1e6 + R.random();
      else if (late) score = R.random() * 10 - turn * turn * 3;
      else {
        const area = sizes[lab[ny * COLS + nx]];
        let freeN = 0;
        for (const [dx, dy] of DIRS) if (this.free(nx + dx, ny + dy)) freeN++;
        score = Math.min(area, 250) + freeN * 6 - (turn !== 0) * 4 + R.uniform(0, 10 + 25 * (1 - skill));
        for (const [ox, oy] of this.orbs) {
          const dist = Math.abs(ox - nx) + Math.abs(oy - ny);
          if (dist < 12) score += (12 - dist) * 4;
        }
        for (const o of this.sn) {
          if (o === s || !o.alive) continue;
          const px = o.x + DIRS[o.d][0] * 3, py = o.y + DIRS[o.d][1] * 3;
          const dist = Math.abs(px - nx) + Math.abs(py - ny);
          if (dist < 6) score += (6 - dist) * 5 * skill;
        }
      }
      if (score > best) { best = score; bestD = nd; }
    }
    return bestD;
  }

  botBoost(s) {
    if (s.cd > 0) return;
    const skill = this.bots[s.i].skill;
    const [dx, dy] = DIRS[s.d];
    for (let k = 1; k <= 6; k++) if (!this.free(s.x + dx * k, s.y + dy * k)) return;   // nur mit freier Bahn
    if (this.r.random() < 0.01 + 0.03 * skill) s.boostReq = true;
  }

  stats() {
    return this.sn.map((s) => (s.alive ? "SURVIVED" : `OUT ${Math.floor(s.outAt / FPS / 60)}:${String(Math.floor(s.outAt / FPS) % 60).padStart(2, "0")}`));
  }

  // Zustand: Koepfe, neue Spurfelder seit dem letzten Mal, Kugeln (das ganze Feld nur beim ersten Mal)
  snapshot() {
    const out = {
      f: this.f,
      h: this.sn.map((s) => [s.x, s.y, s.d, s.alive ? 1 : 0, s.boost > 0 ? 1 : 0, s.cd, s.len]),
      c: this.cells,
      o: this.orbs.map((o) => [o[0], o[1]]),
      e: this.events,
    };
    if (this.full || this.f % 60 === 0) { out.g = encodeGrid(this.grid); this.full = false; }   // ab und zu komplett (Abgleich)
    this.cells = [];
    return out;
  }
}
