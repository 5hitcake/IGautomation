// QUAD PONG – gemeinsame Spiellogik (Server rechnet, Browser zeichnet).
// Pong mit vier Seiten: jeder verteidigt seine Wand, 3 Leben, der Letzte gewinnt. Mit der Zeit kommen
// mehr Baelle und alles wird schneller. Portiert aus scripts/party/games/quadpong.py.
// Koordinaten im Feld: 0..SIZE. Seite 0 unten, 1 oben, 2 links, 3 rechts. Schlaeger-Position = entlang
// der Seite (unten/oben: x, links/rechts: y).
import { rng } from "./sumo.js";

export const FPS = 30;
export const SIZE = 172, CORNER = 16, PAD_LEN = 32, PAD_T = 4, LIVES = 3, BALL_R = 2;
export const MAX_SECONDS = 90;
const SUB = 4, DT = 1 / (FPS * SUB);
export const PAD_SPEED = 165;
export const HUMAN_PAD = 1.55;   // Tastatur-Tempo
export const HUMAN_SLIDE = 5;    // Server-Obergrenze fuer den Daumen-Schlaeger (~800 px/s, wirkt fast sofort)   // Menschen-Schlaeger schneller als Bots (Handy-Steuerung, Netz)
const PAD_LO = CORNER + PAD_LEN / 2 - 2, PAD_HI = SIZE - CORNER - PAD_LEN / 2 + 2;
export const SMASH_LEN = Math.round(1.2 * FPS), SMASH_CD = Math.round(4 * FPS);
const HUMAN_GRACE = 6;
const HUMAN_LATE = 9;    // Netz: beim Menschen darf der Ball etwas weiter hinter die Linie, bevor er als verpasst zaehlt   // Netz-Verzoegerung: der Server-Schlaeger eines Menschen ist ein paar Pixel breiter

export const clampPad = (p) => Math.min(PAD_HI, Math.max(PAD_LO, p));

export class PongGame {
  constructor(seed, bots) {
    this.r = rng(seed);
    this.bots = bots;
    this.f = 0;
    this.events = [];
    this.over = false;
    this.ranking = null;
    this.outOrder = [];
    this.pl = [0, 1, 2, 3].map((i) => ({
      i, pad: SIZE / 2, target: SIZE / 2, lives: LIVES, alive: true, flash: 0, think: 0, aimBall: null, aimOff: 0,
      smash: 0, cd: 2 * FPS, smashReq: false, outAt: 0,
    }));
    this.balls = [];
    this.pending = [Math.round(1.0 * FPS)];
    this.nextId = 1;
  }

  get t() { return this.f / FPS; }

  // Mensch: {p: gewuenschte Schlaeger-Position} (der Browser rechnet den eigenen Schlaeger vor), {b: 1} = SMASH
  input(i, m) {
    const p = this.pl[i];
    if (!p || !p.alive) return;
    if (Number.isFinite(m.p)) p.target = clampPad(Number(m.p));
    if (m.b) p.smashReq = true;
  }

  speedFloor() { return Math.min(210, 92 + this.t * 2.4); }

  wantBalls() {
    const n = this.pl.filter((p) => p.alive).length, f = this.f;
    const k = 1 + (f > 8 * FPS) + (f > 22 * FPS);
    return n > 2 ? Math.min(k, Math.max(1, n - 1)) : 1 + (f > 35 * FPS);
  }

  spawn() {
    const R = this.r;
    const alive = this.pl.filter((p) => p.alive);
    const to = alive[Math.floor(R.random() * alive.length)].i;
    const base = [Math.PI / 2, -Math.PI / 2, Math.PI, 0][to] + R.uniform(-0.6, 0.6);
    const sp = this.speedFloor();
    this.balls.push({ id: this.nextId++, x: SIZE / 2, y: SIZE / 2, vx: Math.cos(base) * sp, vy: Math.sin(base) * sp, owner: -1, smash: false });
    this.events.push(["spawn"]);
  }

  step() {
    if (this.over) return;
    this.events = [];
    const R = this.r;
    if (this.balls.length + this.pending.length < this.wantBalls()) this.pending.push(Math.round(0.9 * FPS));
    this.pending = this.pending.map((p) => p - 1);
    while (this.pending.length && this.pending[0] <= 0) { this.pending.shift(); this.spawn(); }

    for (const p of this.pl) {
      if (!p.alive) continue;
      p.cd = Math.max(0, p.cd - 1);
      p.smash = Math.max(0, p.smash - 1);
      if (this.bots[p.i]) this.botThink(p);
      if (p.smashReq) {
        p.smashReq = false;
        if (p.cd === 0) { p.smash = SMASH_LEN; p.cd = SMASH_CD; this.events.push(["smash", p.i]); }
      }
    }
    for (let s = 0; s < SUB && !this.over; s++) {
      for (const p of this.pl) {
        if (!p.alive) continue;
        const d = clampPad(p.target) - p.pad, max = PAD_SPEED * DT * (this.bots[p.i] ? 1 : HUMAN_SLIDE);   // Mensch: folgt dem Daumen (Schieberegler)
        p.pad += Math.max(-max, Math.min(max, d));
      }
      for (const b of [...this.balls]) {
        b.x += b.vx * DT; b.y += b.vy * DT;
        this.collide(b, R);
        if (this.pl.filter((p) => p.alive).length <= 1) break;
      }
      if (this.pl.filter((p) => p.alive).length <= 1) break;
    }
    for (const p of this.pl) p.flash = Math.max(0, p.flash - 1);
    this.f++;
    if (this.pl.filter((p) => p.alive).length <= 1 || this.f >= MAX_SECONDS * FPS) this.finish();
  }

  collide(b, R) {
    const x = b.x, y = b.y, r = BALL_R, s2 = Math.SQRT2;
    const inside = x >= 0 && x <= SIZE && y >= 0 && y <= SIZE;   // hinter der Linie keine Eckwand mehr
    for (const [cx, cy, nx, ny] of inside ? [[0, 0, 1, 1], [SIZE, 0, -1, 1], [0, SIZE, 1, -1], [SIZE, SIZE, -1, -1]] : []) {
      const dist = ((x - cx) * nx + (y - cy) * ny) / s2;
      if (dist < CORNER / s2 + r - 1) {
        const n = [nx / s2, ny / s2], dot = b.vx * n[0] + b.vy * n[1];
        if (dot < 0) { b.vx -= 2 * dot * n[0]; b.vy -= 2 * dot * n[1]; this.events.push(["wall"]); return; }
      }
    }
    const checks = [[0, y > SIZE - PAD_T - r, x, b.vy > 0], [1, y < PAD_T + r, x, b.vy < 0], [2, x < PAD_T + r, y, b.vx < 0], [3, x > SIZE - PAD_T - r, y, b.vx > 0]];
    for (const [side, crossed, along, moving] of checks) {
      if (!crossed || !moving) continue;
      const p = this.pl[side];
      if (!p.alive) {
        if (side < 2) b.vy = -b.vy; else b.vx = -b.vx;
        this.events.push(["wall"]);
        return;
      }
      const half = PAD_LEN / 2 + r + (this.bots[side] ? 0 : HUMAN_GRACE);
      const off = (along - p.pad) / half;
      if (Math.abs(off) <= 1) {
        let sp = Math.min(270, Math.max(Math.hypot(b.vx, b.vy) * 1.045, 95));
        b.smash = p.smash > 0;
        if (b.smash) { sp = Math.min(330, sp * 1.4); p.smash = 0; }
        const ang = Math.max(-1, Math.min(1, off)) + R.uniform(-0.05, 0.05);
        if (side === 0) { b.vx = Math.sin(ang) * sp; b.vy = -Math.cos(ang) * sp; }
        else if (side === 1) { b.vx = Math.sin(ang) * sp; b.vy = Math.cos(ang) * sp; }
        else if (side === 2) { b.vx = Math.cos(ang) * sp; b.vy = Math.sin(ang) * sp; }
        else { b.vx = -Math.cos(ang) * sp; b.vy = Math.sin(ang) * sp; }
        b.owner = side;
        this.events.push(["hit", side, b.smash ? 1 : 0]);
        return;
      }
      const late = r + (this.bots[side] ? 0 : HUMAN_LATE);
      const beyond = [y > SIZE + late, y < -late, x < -late, x > SIZE + late][side];
      if (beyond) {
        this.balls.splice(this.balls.indexOf(b), 1);
        p.lives--; p.flash = 10;
        if (p.lives <= 0) {
          p.alive = false; p.outAt = this.f; this.outOrder.push(side);
          this.events.push(["out", side, b.owner]);
        } else this.events.push(["miss", side, b.owner]);
      }
      return;
    }
  }

  // Zeit bis zur Seite und Treffpunkt (entlang der Seite), mit Spiegelung an den Nachbarwaenden
  predict(b, side) {
    let eta, along, v;
    if (side === 0 && b.vy > 0) { eta = (SIZE - b.y) / b.vy; along = b.x; v = b.vx; }
    else if (side === 1 && b.vy < 0) { eta = b.y / -b.vy; along = b.x; v = b.vx; }
    else if (side === 2 && b.vx < 0) { eta = b.x / -b.vx; along = b.y; v = b.vy; }
    else if (side === 3 && b.vx > 0) { eta = (SIZE - b.x) / b.vx; along = b.y; v = b.vy; }
    else return null;
    let pos = (((along + v * eta) % (2 * SIZE)) + 2 * SIZE) % (2 * SIZE);
    if (pos > SIZE) pos = 2 * SIZE - pos;
    return [eta, pos];
  }

  botThink(p) {
    const R = this.r, skill = this.bots[p.i].skill;
    if (--p.think > 0) return;
    p.think = R.int(3, 6) + Math.round((1 - skill) * 3);
    let best = null;
    for (const b of this.balls) {
      const pr = this.predict(b, p.i);
      if (pr && (!best || pr[0] < best[0])) best = [pr[0], pr[1], b];
    }
    if (best) {
      const [eta, pos, b] = best;
      const spd = Math.hypot(b.vx, b.vy);
      const err = R.gauss(0, (3 + spd * 0.018 + eta * 9) * (1.7 - skill));
      if (b.id !== p.aimBall) { p.aimBall = b.id; p.aimOff = R.uniform(-0.75, 0.75) * skill; }
      p.target = pos - p.aimOff * PAD_LEN / 2 + err;
      if (p.cd === 0 && eta < 0.5 && R.random() < 0.03 * skill) p.smashReq = true;
    } else p.target = SIZE / 2 + R.uniform(-10, 10);
  }

  finish() {
    const alive = this.pl.filter((p) => p.alive).sort((a, b) => b.lives - a.lives || a.i - b.i);
    this.ranking = [...alive.map((p) => p.i), ...[...this.outOrder].reverse()];
    this.over = true;
  }

  stats() {
    return this.pl.map((p) => (p.alive ? `${p.lives} HP LEFT` : `OUT ${Math.floor(p.outAt / FPS / 60)}:${String(Math.floor(p.outAt / FPS) % 60).padStart(2, "0")}`));
  }

  snapshot() {
    return {
      f: this.f,
      p: this.pl.map((p) => [Math.round(p.pad * 10), p.lives, p.alive ? 1 : 0, p.flash, p.smash > 0 ? 1 : 0, p.cd]),
      b: this.balls.map((b) => [b.id, Math.round(b.x * 10), Math.round(b.y * 10), Math.round(b.vx), Math.round(b.vy), b.owner, b.smash ? 1 : 0]),
      e: this.events,
    };
  }
}
