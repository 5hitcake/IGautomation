// COIN MAZE – gemeinsame Spiellogik (Server rechnet, Browser zeichnet).
// Labyrinth voller Muenzen, Schleim-Monster jagen die Spieler. Nach 60 s gewinnt, wer die meisten
// Muenzen hat. Wer erwischt wird, verliert ein Viertel seiner Muenzen. Kristalle machen kurz
// unbesiegbar: dann kann man Monster fangen (+5). Portiert aus scripts/party/games/coinmaze.py.
import { rng } from "./sumo.js";

export const FPS = 30;
export const MC = 15, MR = 21, CELL = 11, MX0 = 7, MY0 = 26;
export const MAX_SECONDS = 60;
const STARTS = [[1, MR - 2], [MC - 2, 1], [1, 1], [MC - 2, MR - 2]];
export const DIRS = [[0, -1], [1, 0], [0, 1], [-1, 0]];   // hoch, rechts, runter, links (wie Steuerkreuz)
const CAVE = [MC >> 1, MR >> 1];
const P_SPEED = 5.6, SPRINT_X = 1.45, SPRINT_LEN = Math.round(1.2 * FPS), SPRINT_CD = Math.round(6 * FPS);
const POWER_LEN = Math.round(4.5 * FPS), STUN_LEN = Math.round(1.6 * FPS);
const key = (x, y) => y * MC + x;
const GRACE = Math.round(0.22 * FPS);   // so spaet darf ein Tipp noch kommen und trotzdem an der gesehenen Abzweigung abbiegen

export function makeMaze(R) {
  // symmetrisches Labyrinth mit Schleifen, true = Wand
  const half = (MC >> 1) + 1;
  const wall = Array.from({ length: MR }, () => Array(MC).fill(true));
  const D = [[1, 0], [-1, 0], [0, 1], [0, -1]];
  const stack = [[1, 1]];
  wall[1][1] = false;
  while (stack.length) {
    const [x, y] = stack[stack.length - 1];
    const nb = D.map(([dx, dy]) => [x + dx * 2, y + dy * 2, dx, dy])
      .filter(([nx, ny]) => nx >= 1 && nx < half && ny >= 1 && ny < MR - 1 && wall[ny][nx]);
    if (!nb.length) { stack.pop(); continue; }
    const [nx, ny, dx, dy] = nb[Math.floor(R.random() * nb.length)];
    wall[y + dy][x + dx] = false; wall[ny][nx] = false;
    stack.push([nx, ny]);
  }
  for (let y = 1; y < MR - 1; y++) {
    for (let x = 1; x < half; x++) {
      if (wall[y][x] && R.random() < 0.32) {
        const h = !wall[y][x - 1] && x + 1 < MC && !wall[y][x + 1];
        const v = !wall[y - 1][x] && !wall[y + 1][x];
        if (h !== v) wall[y][x] = false;
      }
    }
  }
  for (let y = 1; y < MR - 1; y += 2) if (R.random() < 0.6) wall[y][half - 1] = false;
  for (let y = 0; y < MR; y++) for (let x = half; x < MC; x++) wall[y][x] = wall[y][MC - 1 - x];
  const cy = MR >> 1;
  for (let x = (MC >> 1) - 1; x <= (MC >> 1) + 1; x++) wall[cy][x] = false;
  wall[cy - 1][MC >> 1] = false; wall[cy + 1][MC >> 1] = false;
  return wall;
}

function bfs(wall, sx, sy) {
  const dist = new Int16Array(MC * MR).fill(-1);
  const q = [key(sx, sy)];
  dist[q[0]] = 0;
  for (let h = 0; h < q.length; h++) {
    const c = q[h], x = c % MC, y = (c / MC) | 0;
    for (const [dx, dy] of DIRS) {
      const nx = x + dx, ny = y + dy;
      if (nx < 0 || nx >= MC || ny < 0 || ny >= MR || wall[ny][nx]) continue;
      const k = key(nx, ny);
      if (dist[k] < 0) { dist[k] = dist[c] + 1; q.push(k); }
    }
  }
  return dist;
}

class Mover {
  constructor(x, y, speed) { this.x = x; this.y = y; this.nx = x; this.ny = y; this.prog = 0; this.speed = speed; this.d = -1; }
  get px() { return this.x + (this.nx - this.x) * this.prog; }
  get py() { return this.y + (this.ny - this.y) * this.prog; }
  moving() { return this.nx !== this.x || this.ny !== this.y; }
  reset(x, y) { this.x = this.nx = x; this.y = this.ny = y; this.prog = 0; this.d = -1; }
}

export class MazeGame {
  constructor(seed, bots) {
    this.r = rng(seed);
    this.bots = bots;
    this.f = 0;
    this.events = [];
    this.over = false;
    this.ranking = null;
    this.wall = makeMaze(this.r);
    const open = [];
    for (let y = 0; y < MR; y++) for (let x = 0; x < MC; x++) if (!this.wall[y][x]) open.push([x, y]);
    this.coins = new Uint8Array(MC * MR);
    for (const [x, y] of open) {
      if (STARTS.some(([sx, sy]) => sx === x && sy === y)) continue;
      if (Math.abs(x - CAVE[0]) + Math.abs(y - CAVE[1]) <= 1) continue;
      this.coins[key(x, y)] = 1;
    }
    this.eatenAt = new Map();
    const spots = [[3, 5], [MC - 4, 5], [3, MR - 6], [MC - 4, MR - 6]]
      .map(([gx, gy]) => open.reduce((b, c) => (Math.abs(c[0] - gx) + Math.abs(c[1] - gy) < Math.abs(b[0] - gx) + Math.abs(b[1] - gy) ? c : b)));
    this.gems = spots.map(([x, y]) => ({ x, y, back: 0 }));
    for (const g of this.gems) this.coins[key(g.x, g.y)] = 0;
    this.pl = STARTS.map(([x, y], i) => Object.assign(new Mover(x, y, P_SPEED), {
      i, score: 0, power: 0, stun: 0, safe: 0, trail: [], want: -1, sprint: 0, cd: 2 * FPS, sprintReq: false, caught: 0,
    }));
    this.mon = [0, 1, 2].map((m) => Object.assign(new Mover(CAVE[0], CAVE[1], 4.4), {
      release: [Math.round(1.5 * FPS), 5 * FPS, 10 * FPS][m], scared: 0, home: 0,
    }));
    this.coinsDirty = true;
    this.full = true;
    this.leader = -1;
  }

  get t() { return this.f / FPS; }
  open(x, y) { return x >= 0 && x < MC && y >= 0 && y < MR && !this.wall[y][x]; }

  // {d: 0..3 gewuenschte Richtung (bleibt gespeichert, bis sie moeglich ist), b: 1 = Sprint}
  input(i, m) {
    const p = this.pl[i];
    if (!p) return;
    const d = Number(m.d);
    if (Number.isInteger(d) && d >= 0 && d < 4) {
      p.want = d;
      // Umdrehen geht sofort, auch mitten zwischen zwei Feldern
      if (p.moving() && d === (p.d + 2) % 4) {
        [p.x, p.nx] = [p.nx, p.x]; [p.y, p.ny] = [p.ny, p.y];
        p.prog = 1 - p.prog; p.d = d;
      } else if (p.moving() && d !== p.d && !p.stun) this.lateTurn(p, d);
    }
    if (m.b) p.sprintReq = true;
  }

  // Ausgleich fuer die Netz-Verzoegerung: kam der Tipp kurz nachdem man an einer passenden Abzweigung
  // vorbei ist, wird an dieser Abzweigung abgebogen (die zurueckgelegte Strecke laeuft man in der neuen
  // Richtung weiter). So zaehlt, was der Spieler auf dem Bildschirm gesehen hat.
  lateTurn(p, d) {
    const [dx, dy] = DIRS[d];
    if (this.open(p.nx + dx, p.ny + dy)) return;   // naechste Abzweigung passt ohnehin -> normal merken
    let done = p.prog;
    for (let k = p.trail.length - 1; k >= 0; k--) {
      const c = p.trail[k];
      if (this.f - c.f > GRACE) break;
      if (this.open(c.x + dx, c.y + dy)) {
        if (done >= 1) return;
        p.x = c.x; p.y = c.y; p.nx = c.x + dx; p.ny = c.y + dy; p.prog = done; p.d = d;
        p.trail.length = k;
        return;
      }
      done += 1;
    }
  }

  step() {
    if (this.over) return;
    this.events = [];
    const f = this.f, t = this.t, R = this.r;
    for (const [k, fe] of this.eatenAt) {
      if (f - fe > 10 * FPS) { this.coins[k] = R.random() < 0.08 ? 3 : 1; this.eatenAt.delete(k); this.coinsDirty = true; }
    }
    for (const g of this.gems) if (g.back && f >= g.back) g.back = 0;
    for (const m of this.mon) m.speed = (3.9 + t * 0.03) * (m.scared ? 0.55 : 1);

    for (const p of this.pl) {
      p.safe = Math.max(0, p.safe - 1);
      if (p.stun) { p.stun--; continue; }
      p.cd = Math.max(0, p.cd - 1);
      p.sprint = Math.max(0, p.sprint - 1);
      if (this.bots[p.i]) this.botSprint(p);
      if (p.sprintReq) {
        p.sprintReq = false;
        if (p.cd === 0) { p.sprint = SPRINT_LEN; p.cd = SPRINT_CD; this.events.push(["sprint", p.i]); }
      }
      if (!p.moving()) this.decide(p);
      if (p.moving()) {
        p.prog += p.speed / FPS * (p.power ? 1.2 : 1) * (p.sprint ? SPRINT_X : 1);
        if (p.prog >= 1) {
          const over = p.prog - 1;
          p.x = p.nx; p.y = p.ny; p.prog = 0;
          this.arrive(p);
          this.decide(p);
          if (p.moving()) p.prog = Math.min(0.9, over);
        }
      }
      p.power = Math.max(0, p.power - 1);
    }

    for (const m of this.mon) {
      if (m.release > 0) { m.release--; continue; }
      if (m.home > 0) { m.home--; continue; }
      m.scared = Math.max(0, m.scared - 1);
      if (!m.moving()) this.monsterStep(m);
      m.prog += m.speed / FPS;
      if (m.prog >= 1) { m.x = m.nx; m.y = m.ny; m.prog = 0; this.monsterStep(m); }
    }

    for (const m of this.mon) {
      if (m.release > 0 || m.home > 0) continue;
      for (const p of this.pl) {
        if (p.stun || (p.safe && !p.power)) continue;   // kurz nach dem Erwischtwerden geschuetzt
        if (Math.abs(p.px - m.px) + Math.abs(p.py - m.py) >= 0.7) continue;
        if (m.scared && p.power) {
          p.score += 5;
          m.home = 3 * FPS; m.scared = 0; m.reset(CAVE[0], CAVE[1]);
          this.events.push(["zap", p.i, p.px * 10 | 0, p.py * 10 | 0]);
        } else if (!p.power) {
          const lost = p.score >> 2;
          p.score -= lost; p.caught++;
          this.events.push(["caught", p.i, lost, p.px * 10 | 0, p.py * 10 | 0]);
          p.stun = STUN_LEN; p.safe = STUN_LEN + FPS;
          p.reset(...STARTS[p.i]); p.want = -1; p.trail = [];
        }
        break;
      }
    }
    const lead = this.pl.reduce((b, p) => (p.score > b.score ? p : b), this.pl[0]);
    if (lead.score > 0 && lead.i !== this.leader && this.pl.every((p) => p === lead || p.score < lead.score)) {
      if (this.leader >= 0) this.events.push(["lead", lead.i]);
      this.leader = lead.i;
    }
    this.f++;
    if (this.f >= MAX_SECONDS * FPS) this.finish();
  }

  // naechstes Feld waehlen: Wunschrichtung, sonst geradeaus weiter, sonst stehen bleiben
  decide(p) {
    if (this.bots[p.i]) { p.want = this.botDir(p); }
    for (const d of [p.want, p.d]) {
      if (d < 0) continue;
      const nx = p.x + DIRS[d][0], ny = p.y + DIRS[d][1];
      if (this.open(nx, ny)) { p.nx = nx; p.ny = ny; p.d = d; return; }
    }
    p.nx = p.x; p.ny = p.y;
  }

  arrive(p) {
    p.trail.push({ x: p.x, y: p.y, f: this.f });
    if (p.trail.length > 4) p.trail.shift();
    const k = key(p.x, p.y);
    if (this.coins[k]) {
      p.score += this.coins[k];
      this.events.push(["coin", p.i, this.coins[k]]);
      this.coins[k] = 0; this.eatenAt.set(k, this.f); this.coinsDirty = true;
    }
    for (const g of this.gems) {
      if (g.back || g.x !== p.x || g.y !== p.y) continue;
      g.back = this.f + 12 * FPS;
      p.power = POWER_LEN;
      for (const m of this.mon) if (m.release <= 0 && !m.home) m.scared = POWER_LEN;
      this.events.push(["gem", p.i]);
    }
  }

  monsterStep(m) {
    const R = this.r;
    let nb = DIRS.map(([dx, dy], d) => [m.x + dx, m.y + dy, d]).filter(([x, y]) => this.open(x, y));
    if (nb.length > 1 && m.d >= 0) nb = nb.filter(([, , d]) => d !== (m.d + 2) % 4);
    const targets = this.pl.filter((p) => !p.stun).map((p) => key(p.x, p.y));
    let pick;
    if (!targets.length || R.random() < 0.22) pick = nb[Math.floor(R.random() * nb.length)];
    else {
      const score = ([x, y]) => { const d = bfs(this.wall, x, y); return Math.min(...targets.map((k) => (d[k] < 0 ? 99 : d[k]))); };
      const sc = nb.map((n) => [score(n), n]);
      sc.sort((a, b) => (m.scared ? b[0] - a[0] : a[0] - b[0]));
      pick = sc[0][1];
    }
    m.nx = pick[0]; m.ny = pick[1]; m.d = pick[2];
  }

  // ---- Bots: Wegsuche mit Gefahrenkarte (Naehe zu Monstern kostet)
  danger(skill) {
    const dz = new Float32Array(MC * MR);
    for (const m of this.mon) {
      if (m.release > 0 || m.scared || m.home) continue;
      const d = bfs(this.wall, m.nx, m.ny);
      for (let k = 0; k < d.length; k++) if (d[k] >= 0 && d[k] <= 4) dz[k] += (5 - d[k]) * 6 * (0.5 + skill * 0.5);
    }
    return dz;
  }

  botDir(p) {
    const skill = this.bots[p.i].skill, R = this.r;
    const careless = R.random() < 0.08 + (1 - skill) * 0.25;
    const dz = careless ? new Float32Array(MC * MR) : this.danger(skill);
    const src = key(p.x, p.y);
    const dist = new Float32Array(MC * MR).fill(1e9), first = new Int8Array(MC * MR).fill(-1);
    dist[src] = 0;
    const heap = [[0, src]];
    while (heap.length) {
      let bi = 0;
      for (let k = 1; k < heap.length; k++) if (heap[k][0] < heap[bi][0]) bi = k;
      const [d, c] = heap[bi]; heap[bi] = heap[heap.length - 1]; heap.pop();
      if (d > dist[c]) continue;
      const x = c % MC, y = (c / MC) | 0;
      DIRS.forEach(([dx, dy], dir) => {
        const nx = x + dx, ny = y + dy;
        if (!this.open(nx, ny)) return;
        const n = key(nx, ny), nd = d + 1 + dz[n] + R.random() * 0.3;
        if (nd < dist[n]) { dist[n] = nd; first[n] = c === src ? dir : first[c]; heap.push([nd, n]); }
      });
    }
    let nearThreat = dz[src] > 12;
    for (const [dx, dy] of DIRS) if (this.open(p.x + dx, p.y + dy) && dz[key(p.x + dx, p.y + dy)] > 12) nearThreat = true;
    let best = -1e9, bestDir = -1;
    for (let c = 0; c < dist.length; c++) {
      if (c === src || dist[c] >= 1e9) continue;
      const x = c % MC, y = (c / MC) | 0, d = dist[c];
      let v = 0;
      if (this.coins[c]) {
        v += this.coins[c];
        if (this.pl.some((q) => q !== p && Math.abs(q.x - x) + Math.abs(q.y - y) < d * 0.5)) v *= 0.7;
      }
      if (this.gems.some((g) => !g.back && g.x === x && g.y === y)) v += nearThreat ? 8 * skill + 2 : 1.5;
      if (p.power) for (const m of this.mon) if (m.scared && m.x === x && m.y === y) v += 10;
      if (v <= 0) continue;
      const s = v / (d + 1.5) ** 1.3;
      if (s > best) { best = s; bestDir = first[c]; }
    }
    if (bestDir < 0) {
      const ok = DIRS.map((_, d) => d).filter((d) => this.open(p.x + DIRS[d][0], p.y + DIRS[d][1]));
      return ok.length ? ok[Math.floor(R.random() * ok.length)] : -1;
    }
    return bestDir;
  }

  botSprint(p) {
    if (p.cd > 0) return;
    if (this.r.random() < 0.004 + 0.012 * this.bots[p.i].skill) p.sprintReq = true;
  }

  finish() {
    this.ranking = [...this.pl].sort((a, b) => b.score - a.score || a.caught - b.caught || a.i - b.i).map((p) => p.i);
    this.over = true;
  }

  stats() { return this.pl.map((p) => `${p.score} COINS`); }

  snapshot() {
    const out = {
      f: this.f,
      p: this.pl.map((p) => [Math.round(p.px * 100), Math.round(p.py * 100), p.d, p.stun, p.power, p.score, p.cd, p.sprint > 0 ? 1 : 0, p.safe > 0 ? 1 : 0]),
      m: this.mon.map((m) => [Math.round(m.px * 100), Math.round(m.py * 100), m.d, m.scared, m.release > 0 || m.home > 0 ? 1 : 0]),
      g: this.gems.filter((g) => !g.back).map((g) => [g.x, g.y]),
      e: this.events,
    };
    if (this.full || this.f % 90 === 0) { out.w = this.wall.map((r) => r.map((v) => (v ? 1 : 0)).join("")).join(""); this.full = false; }
    if (this.coinsDirty || this.f % 90 === 0) { out.c = Array.from(this.coins).join(""); this.coinsDirty = false; }
    return out;
  }
}
