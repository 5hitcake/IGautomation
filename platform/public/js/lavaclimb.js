// LAVA CLIMB – gemeinsame Spiellogik (Server rechnet, Browser zeichnet).
// Von Plattform zu Plattform nach oben springen, waehrend die Lava steigt. Brueckelsteine brechen weg,
// Federn katapultieren nach oben, blaue Plattformen wandern. Wer die Lava beruehrt, ist raus.
// Portiert aus scripts/party/games/lavaclimb.py. Plattformen entstehen im Browser aus demselben Seed.
import { rng } from "./sumo.js";

export const FPS = 30;
export const GRAV = 560, JUMP_V = 318, SPRING_V = 470, AIR_SPEED = 92, PW = 4;
export const WALL_L = 8, WALL_R = 172, ROW_H = 30, ROWS = 420;
export const MAX_SECONDS = 90;
export const KINDS = ["ground", "stone", "crumble", "spring", "move"];
const CRUMBLE = Math.round(0.55 * FPS);
const COYOTE = Math.round(0.12 * FPS);       // kurz nach dem Abrutschen darf man noch springen
export const JUMP_BUFFER = Math.round(0.27 * FPS);   // Sprung kurz vor der Landung wird gemerkt
export const CRUMBLE_FRAMES = CRUMBLE;
const REMOTE_STALE = 15;   // so lange gilt eine Positionsmeldung vom Handy, danach rechnet wieder der Server

export function rowsBetween(byRow, y0, y1) {
  const a = Math.max(0, Math.floor(Math.min(y0, y1) / ROW_H) - 1), b = Math.min(ROWS - 1, Math.ceil(Math.max(y0, y1) / ROW_H) + 1);
  const out = [];
  for (let r = a; r <= b; r++) out.push(...byRow[r]);
  return out;
}

function doJump(p, v, w) { p.on = null; p.vy = v; p.coyote = 0; p.jumpReq = -99; w.emit(["jump", p.i]); }

// Ein Bewegungsschritt fuer eine Spielfigur. Laeuft gleich auf dem Server (Bots, Ersatz) und im Browser
// (Vorhersage der eigenen Figur, damit Springen sofort passiert). w: { plats, byRow, f, t, gone(k), crack(k),
// emit(e), landWait(p, bot), botJump(p), airTarget(p) }
export function moveJumper(p, ix, w, bot = null) {
  const f = w.f, t = w.t;
  if (p.on !== null) {
    const pl = w.plats[p.on];
    if (w.gone(p.on)) { p.on = null; p.vy = 0; p.coyote = COYOTE; w.emit(["fall", p.i]); }
    else {
      const [x0, x1] = platX(pl, t);
      if (pl.kind === "move") p.x += x0 - platX(pl, t - 1 / FPS)[0];
      p.y = pl.y;
      if (bot) {
        p.x = Math.min(Math.max(p.x, x0 + 1), x1 - 1);
        if (--p.wait <= 0) w.botJump(p);
      } else {
        p.x = Math.min(Math.max(p.x + ix * AIR_SPEED / FPS, WALL_L + PW), WALL_R - PW);
        if (f - p.jumpReq <= JUMP_BUFFER) doJump(p, JUMP_V, w);
        else if (p.x < x0 - PW + 1 || p.x > x1 + PW - 1) { p.on = null; p.vy = 0; p.coyote = COYOTE; }   // abgerutscht
      }
    }
  }
  if (p.on === null) {
    if (!bot && p.coyote > 0 && f - p.jumpReq <= JUMP_BUFFER && p.vy <= 0) doJump(p, JUMP_V, w);
    p.coyote = Math.max(0, p.coyote - 1);
    p.vx = bot ? Math.max(-AIR_SPEED, Math.min(AIR_SPEED, (p.tx - p.x) * 6)) : ix * AIR_SPEED;
    p.vy -= GRAV / FPS;
    let ny = p.y + p.vy / FPS;
    p.x = Math.min(Math.max(p.x + p.vx / FPS, WALL_L + PW), WALL_R - PW);
    if (p.vy < 0) {
      for (const k of rowsBetween(w.byRow, ny, p.y)) {
        const pl = w.plats[k];
        if (w.gone(k) || !(p.y >= pl.y && pl.y >= ny)) continue;
        const [x0, x1] = platX(pl, t);
        if (p.x < x0 - PW + 1 || p.x > x1 + PW - 1) continue;
        ny = pl.y; p.on = k; p.vy = 0; p.squash = 4; p.coyote = 0;
        w.landWait(p, bot);
        w.emit(["land", p.i]);
        if (pl.kind === "crumble") w.crack(k);
        if (pl.kind === "spring") {
          doJump(p, SPRING_V, w);
          w.emit(["spring", p.i]);
          if (bot) w.airTarget(p);
        }
        break;
      }
    }
    p.y = ny;
  }
}

export function makePlatforms(seed) {
  const R = rng(seed ^ 0x5eed);
  const plats = [{ x0: WALL_L, x1: WALL_R, y: 0, kind: "ground", phase: 0, row: 0 }];
  let prev = [90];
  for (let row = 1; row < ROWS; row++) {
    const y = row * ROW_H + R.uniform(-4, 4);
    const anchor = prev[Math.floor(R.random() * prev.length)];
    const centers = [Math.min(Math.max(anchor + R.uniform(-48, 48), WALL_L + 20), WALL_R - 20)];
    if (R.random() < 0.6 || row < 3) {
      for (let k = 0; k < 10; k++) {
        const c2 = R.uniform(WALL_L + 20, WALL_R - 20);
        if (Math.abs(c2 - centers[0]) > 50) { centers.push(c2); break; }
      }
    }
    centers.forEach((cx, k) => {
      const w = R.int(24, 36);
      const u = R.random();
      let kind = u < 0.58 ? "stone" : u < 0.78 ? "crumble" : u < 0.86 ? "spring" : "move";
      if (row < 3 || (k === 0 && kind === "crumble" && R.random() < 0.5)) kind = "stone";
      plats.push({ x0: cx - w / 2, x1: cx + w / 2, y, kind, phase: R.uniform(0, 6.28), row });
    });
    prev = centers;
  }
  const byRow = Array.from({ length: ROWS }, () => []);
  plats.forEach((p, k) => byRow[p.row].push(k));
  return { plats, byRow };
}

export function platX(p, t) {
  if (p.kind !== "move") return [p.x0, p.x1];
  const off = Math.sin(t * 1.4 + p.phase) * 16;
  let x0 = p.x0 + off, x1 = p.x1 + off;
  if (x0 < WALL_L) { x1 += WALL_L - x0; x0 = WALL_L; }
  if (x1 > WALL_R) { x0 -= x1 - WALL_R; x1 = WALL_R; }
  return [x0, x1];
}

export class LavaGame {
  constructor(seed, bots) {
    this.seed = seed >>> 0;
    this.r = rng(seed);
    this.bots = bots;
    const { plats, byRow } = makePlatforms(this.seed);
    this.plats = plats; this.byRow = byRow;
    this.broken = new Map();   // Plattform -> Frame, an dem sie bricht
    this.f = 0; this.lava = -40; this.events = []; this.over = false; this.ranking = null; this.outOrder = [];
    this.pl = [0, 1, 2, 3].map((i) => ({
      i, x: 30 + i * 40, y: 0, vy: 0, vx: 0, on: 0, alive: true, wait: 10 + i * 3, tx: 30 + i * 40,
      best: 0, squash: 0, ix: 0, jumpReq: -99, coyote: 0, outAt: 0, remoteF: -999, support: 0,
    }));
  }

  get t() { return this.f / FPS; }
  gone(k, f = this.f) { return this.broken.has(k) && f >= this.broken.get(k); }

  // Mensch: {x: -1..1} Stick seitwaerts (stufenlos), {j: 1} springen
  input(i, m) {
    const p = this.pl[i];
    if (!p || !p.alive) return;
    if (m.x !== undefined) { const x = Number(m.x); if (Number.isFinite(x)) p.ix = Math.max(-1, Math.min(1, x)); }
    if (m.j) p.jumpReq = this.f;
    if (Array.isArray(m.s) && m.s.length === 4) this.remote(p, m.s);
  }

  rowsBetween(y0, y1) { return rowsBetween(this.byRow, y0, y1); }
  emit(e) { this.events.push(e); }
  crack(k) { if (!this.broken.has(k)) this.broken.set(k, this.f + CRUMBLE); }
  landWait(p, bot) { p.wait = Math.round(this.r.int(4, 12) * (1.5 - (bot?.skill ?? 0.5))); }
  jump(p, v = JUMP_V) { doJump(p, v, this); }

  // Handy meldet die eigene (vorhergesagte) Position: plausibel? dann uebernehmen
  remote(p, s) {
    const [x10, y10, vy, on] = s.map(Number);
    const x = x10 / 10, y = y10 / 10;
    if (![x, y, vy, on].every(Number.isFinite)) return;
    if (x < WALL_L + PW - 1 || x > WALL_R - PW + 1 || Math.abs(x - p.x) > 14) return;
    if (y > p.support + 215 || y < this.lava - 60) return;
    const k = on >= 0 ? on : null;
    if (k !== null) {
      const pl = this.plats[k];
      if (!pl || Math.abs(y - pl.y) > 1) return;
      if (this.broken.has(k) && this.f > this.broken.get(k) + 10) return;
      const [x0, x1] = platX(pl, this.t);
      if (x < x0 - PW - 8 || x > x1 + PW + 8) return;
      if (k !== p.on) {
        this.events.push(["land", p.i]);
        p.squash = 4;
        if (pl.kind === "crumble") this.crack(k);
      }
      p.support = pl.y;
    }
    if (vy > p.vy + 200) this.events.push([vy > JUMP_V + 50 ? "spring" : "jump", p.i]);
    p.x = x; p.y = y; p.vy = Math.max(-2000, Math.min(SPRING_V, vy)); p.on = k; p.remoteF = this.f;
  }

  step() {
    if (this.over) return;
    this.events = [];
    const f = this.f, t = this.t;
    const alive = this.pl.filter((p) => p.alive);
    let speed = t < 3 ? 0 : 13 + t * 1.1;
    const top = Math.max(...alive.map((p) => p.y)), low = Math.min(...alive.map((p) => p.y));
    if (low - this.lava > 110) speed *= 1.8;      // Gummiband: abgeschlagene Lava holt auf
    if (top - this.lava > 220) speed *= 1.4;
    this.lava += speed / FPS;
    for (const p of alive) {
      const bot = this.bots[p.i];
      if (bot || this.f - p.remoteF > REMOTE_STALE) moveJumper(p, p.ix, this, bot);   // Handy-Spieler melden ihre Position selbst
      p.squash = Math.max(0, p.squash - 1);
      if (p.on !== null) p.best = Math.max(p.best, p.y);
      if (p.y <= this.lava + 2 - (this.f - p.remoteF <= REMOTE_STALE ? 6 : 0)) {   // Handy sieht die Lava etwas spaeter
        p.alive = false; p.outAt = f; this.outOrder.push(p.i);
        this.events.push(["out", p.i, Math.round(p.x)]);
      }
    }
    this.f++;
    // Runde laeuft immer bis zum Ende (wichtig fuer die Bestenliste): Schluss erst, wenn alle raus sind oder die Zeit um ist
    if (!this.pl.some((p) => p.alive) || this.f >= MAX_SECONDS * FPS) this.finish();
  }

  candidates(p, vy0) {
    const apex = vy0 * vy0 / (2 * GRAV), out = [], t = this.t;
    for (const k of this.rowsBetween(p.y - 40, p.y + apex)) {
      if (k === p.on || (this.broken.has(k) && this.f >= this.broken.get(k) - 5)) continue;
      const pl = this.plats[k], dy = pl.y - p.y;
      if (dy < -40 || dy > apex - 6) continue;
      const disc = vy0 * vy0 - 2 * GRAV * dy;
      if (disc < 0) continue;
      const tf = (vy0 + Math.sqrt(disc)) / GRAV;
      const [x0, x1] = platX(pl, t + tf);
      const cx = Math.min(Math.max(p.x, x0 + 4), x1 - 4);
      if (Math.abs(cx - p.x) > AIR_SPEED * tf * 0.9) continue;
      out.push({ k, pl, dy, cx });
    }
    return out;
  }

  // Bots: erreichbare Plattform waehlen (hoeher besser, Federn toll, Brueckel riskant), mit Zielfehler
  botJump(p) {
    const R = this.r, skill = this.bots[p.i].skill;
    const c = this.candidates(p, JUMP_V);
    if (!c.length) { p.wait = R.int(3, 8); return; }
    let best = -1e9, pick = null;
    for (const o of c) {
      let s = o.dy + R.uniform(0, 14 + (1 - skill) * 16);
      if (o.pl.kind === "spring") s += 30;
      if (o.pl.kind === "crumble") s -= 8;
      if (o.pl.kind === "move") s -= 4;
      s -= Math.abs(o.cx - p.x) * 0.12;
      if (s > best) { best = s; pick = o; }
    }
    p.tx = Math.min(Math.max(pick.cx + R.gauss(0, 5.5 * (1.7 - skill)), WALL_L + PW), WALL_R - PW);
    this.jump(p);
  }

  airTarget(p) {
    const c = this.candidates(p, p.vy);
    if (c.length) {
      const o = c.reduce((a, b) => (b.dy + this.r.uniform(0, 20) > a.dy ? b : a));
      p.tx = o.cx + this.r.gauss(0, 4);
    }
  }

  finish() {
    const alive = this.pl.filter((p) => p.alive).sort((a, b) => b.y - a.y).map((p) => p.i);
    this.ranking = [...alive, ...[...this.outOrder].reverse()];
    this.over = true;
  }

  stats() { return this.pl.map((p) => `${Math.floor(Math.max(0, p.best) / 10)} M`); }

  snapshot() {
    return {
      f: this.f, s: this.seed, lava: Math.round(this.lava * 10),
      p: this.pl.map((p) => [Math.round(p.x * 10), Math.round(p.y * 10), Math.round(p.vy), p.alive ? 1 : 0, p.on === null ? 1 : 0, p.squash, Math.floor(Math.max(0, p.best) / 10), p.on ?? -1]),
      b: [...this.broken].filter(([, at]) => this.f < at + FPS).map(([k, at]) => [k, at - this.f]),
      e: this.events,
    };
  }
}
