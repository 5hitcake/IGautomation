// BLOCK STACK – gemeinsame Spiellogik (Server rechnet, Browser zeichnet und sagt den eigenen Stein voraus).
// Jeder hat seinen eigenen Schacht. Wer 2+ Reihen auf einmal abraeumt, schickt den anderen Muell.
// Wer oben anstoesst, ist raus und behaelt seine Reihen. Nach 2 Minuten (oder wenn nur noch einer
// uebrig ist) gewinnt, wer die meisten Reihen hat; bei Gleichstand, wer laenger dabei war.
// Alle bekommen dieselbe Steinfolge (fair).
import { rng } from "./sumo.js";

export const FPS = 30;
export const COLS = 10, ROWS = 22, HIDDEN = 2;     // oberste 2 Reihen unsichtbar (Spawn)
export const MAX_SECONDS = 120;
export const GARBAGE = 8;
export const NAMES = ["I", "O", "T", "S", "Z", "L", "J"];
const BASE = {
  I: [[0, 1], [1, 1], [2, 1], [3, 1]], O: [[0, 0], [1, 0], [0, 1], [1, 1]], T: [[1, 0], [0, 1], [1, 1], [2, 1]],
  S: [[1, 0], [2, 0], [0, 1], [1, 1]], Z: [[0, 0], [1, 0], [1, 1], [2, 1]], L: [[2, 0], [0, 1], [1, 1], [2, 1]],
  J: [[0, 0], [0, 1], [1, 1], [2, 1]],
};
const BOX = { I: 4, O: 2, T: 3, S: 3, Z: 3, L: 3, J: 3 };
// CELLS[typ][drehung] = Liste [x, y]
export const CELLS = NAMES.map((n) => {
  const out = [];
  let c = BASE[n];
  for (let r = 0; r < 4; r++) { out.push(c); c = c.map(([x, y]) => [BOX[n] - 1 - y, x]); }
  return out;
});
const KICKS = [[0, 0], [-1, 0], [1, 0], [0, -1], [-2, 0], [2, 0], [-1, -1], [1, -1]];
export const ATTACK = [0, 0, 1, 2, 4];             // Reihen auf einmal -> Muell fuer einen Gegner
export const SCORE = [0, 1, 2, 3, 4];              // Wertung = abgeraeumte Reihen
export const ACTIONS = ["l", "r", "cw", "ccw", "h"];
const LOCK_FRAMES = 15, LOCK_RESETS = 12;
const SOFT_SPEED = 20;                             // Reihen pro Sekunde beim schnellen Fallen
export const PRESS_START = 30;                     // ab hier bekommt jeder regelmaessig Muell
const GARBAGE_DELAY = 2 * FPS;                     // Angriffs-Muell kommt spaetestens nach 2 s (auch ohne Landen)
const GARBAGE_CHUNK = 2, CHUNK_GAP = 12;           // in Portionen von 2 Reihen, sichtbar nacheinander

export function gravityAt(t) { return Math.min(14, 1.5 + t * 0.04); }   // Reihen pro Sekunde
export function spawnPiece(type) { return { type, rot: 0, x: NAMES[type] === "O" ? 4 : 3, y: 1, fy: 0, lock: 0, resets: 0 }; }

export function fits(board, type, rot, x, y) {
  for (const [cx, cy] of CELLS[type][rot & 3]) {
    const xx = x + cx, yy = y + cy;
    if (xx < 0 || xx >= COLS || yy >= ROWS) return false;
    if (yy >= 0 && board[yy * COLS + xx]) return false;
  }
  return true;
}

export function landY(board, pc) {
  let y = pc.y;
  while (fits(board, pc.type, pc.rot, pc.x, y + 1)) y++;
  return y;
}

// Wendet eine Aktion auf einen Stein an; true, wenn er sich bewegt hat
export function act(board, pc, a) {
  if (a === "l" || a === "r") {
    const dx = a === "l" ? -1 : 1;
    if (!fits(board, pc.type, pc.rot, pc.x + dx, pc.y)) return false;
    pc.x += dx;
    return true;
  }
  if (a === "cw" || a === "ccw") {
    if (NAMES[pc.type] === "O") return false;
    const rot = (pc.rot + (a === "cw" ? 1 : 3)) & 3;
    for (const [kx, ky] of KICKS) {
      if (fits(board, pc.type, rot, pc.x + kx, pc.y + ky)) { pc.x += kx; pc.y += ky; pc.rot = rot; return true; }
    }
    return false;
  }
  if (a === "h") { pc.y = landY(board, pc); return true; }
  return false;
}

export function heights(board) {
  const h = new Array(COLS).fill(0);
  for (let x = 0; x < COLS; x++) {
    for (let y = 0; y < ROWS; y++) if (board[y * COLS + x]) { h[x] = ROWS - y; break; }
  }
  return h;
}

function evalBoard(board) {
  const h = heights(board);
  let holes = 0, bump = 0;
  for (let x = 0; x < COLS; x++) {
    for (let y = ROWS - h[x] + 1; y < ROWS; y++) if (!board[y * COLS + x]) holes++;
    if (x) bump += Math.abs(h[x] - h[x - 1]);
  }
  return { agg: h.reduce((a, b) => a + b, 0), holes, bump, max: Math.max(...h) };
}

// Volle Reihen entfernen; gibt die Reihen-Indizes zurueck
function clearRows(board) {
  const full = [];
  for (let y = 0; y < ROWS; y++) {
    let ok = true;
    for (let x = 0; x < COLS; x++) if (!board[y * COLS + x]) { ok = false; break; }
    if (ok) full.push(y);
  }
  if (!full.length) return full;
  const keep = [];
  for (let y = 0; y < ROWS; y++) if (!full.includes(y)) keep.push(board.slice(y * COLS, (y + 1) * COLS));
  board.fill(0);
  keep.forEach((row, k) => board.set(row, (full.length + k) * COLS));
  return full;
}

export function encodeBoard(b) { let s = ""; for (const v of b) s += String.fromCharCode(48 + v); return s; }
export function decodeBoard(s) { const b = new Uint8Array(COLS * ROWS); for (let i = 0; i < b.length; i++) b[i] = (s.charCodeAt(i) - 48) || 0; return b; }

export class BlockGame {
  // bots: Array(4) mit null (Mensch) oder {skill: 0..1}
  constructor(seed, bots) {
    this.r = rng(seed);
    this.bagR = rng((seed ^ 0x5bd1e995) >>> 0);
    this.seq = [];
    this.bots = bots;
    this.f = 0;
    this.events = [];
    this.over = false;
    this.ranking = null;
    this.outOrder = [];
    this.pressAt = PRESS_START * FPS;
    this.pl = [0, 1, 2, 3].map((i) => ({
      i, board: new Uint8Array(COLS * ROWS), pc: null, idx: 0, alive: true, lines: 0, score: 0, outAt: 0, sent: 0, pending: 0,
      soft: false, queue: [], ack: 0, qIn: 0, dirty: true, n: 0, plan: null, wait: 0, tries: 0, due: 0,
    }));
    for (const p of this.pl) this.spawn(p);
  }

  get t() { return this.f / FPS; }

  pieceAt(k) {
    while (this.seq.length <= k) {
      const bag = [0, 1, 2, 3, 4, 5, 6];
      for (let i = 6; i > 0; i--) { const j = Math.floor(this.bagR.random() * (i + 1)); [bag[i], bag[j]] = [bag[j], bag[i]]; }
      this.seq.push(...bag);
    }
    return this.seq[k];
  }

  // Nachricht vom Browser: {a: ["l","r","cw","ccw","h"], s: 0/1 schnell fallen, q: Nummer der letzten Aktion}
  input(i, msg) {
    const p = this.pl[i];
    if (!p || !p.alive) return;
    const acts = Array.isArray(msg.a) ? msg.a.slice(0, 12) : [];
    for (const a of acts) if (ACTIONS.includes(a) && p.queue.length < 24) p.queue.push(a);
    p.soft = !!msg.s;
    const q = Number(msg.q);
    if (Number.isFinite(q) && q >= p.qIn) p.qIn = q;
  }

  step() {
    if (this.over) return;
    this.events = [];
    const t = this.t, g = gravityAt(t) / FPS;
    if (this.f >= this.pressAt) {   // Druck: bei allen waechst sofort eine Muellreihe von unten (Troedeln hilft nicht)
      for (const p of this.pl) if (p.alive) this.addGarbage(p, 1);
      this.events.push(["press"]);
      this.pressAt += Math.round(Math.max(4, 10 - (t - PRESS_START) / 12) * FPS);
    }
    for (const p of this.pl) {
      if (p.alive && p.pending > 0 && this.f >= p.due) {   // Angriff kommt an, auch wenn der Stein noch faellt
        const g = Math.min(p.pending, GARBAGE_CHUNK);
        p.pending -= g;
        this.addGarbage(p, g);
        p.due = this.f + (p.pending ? CHUNK_GAP : GARBAGE_DELAY);
      }
      if (!p.alive) continue;
      if (this.bots[p.i]) this.botStep(p);
      let hard = false;
      for (const a of p.queue) {
        if (!p.pc) break;
        if (a === "h") { act(p.board, p.pc, "h"); hard = true; break; }
        if (act(p.board, p.pc, a) && p.pc.lock > 0 && p.pc.resets < LOCK_RESETS) { p.pc.lock = 0; p.pc.resets++; }
      }
      p.queue.length = 0;
      p.ack = p.qIn;
      if (!p.pc) continue;
      if (hard) { this.lock(p, true); continue; }
      const pc = p.pc;
      if (fits(p.board, pc.type, pc.rot, pc.x, pc.y + 1)) {
        pc.fy += p.soft ? Math.max(g, SOFT_SPEED / FPS) : g;
        while (pc.fy >= 1) {
          pc.fy -= 1;
          if (fits(p.board, pc.type, pc.rot, pc.x, pc.y + 1)) pc.y++;
          else { pc.fy = 0; break; }
        }
        pc.lock = 0;
      } else {
        pc.fy = 0;
        if (++pc.lock >= (p.soft ? 8 : LOCK_FRAMES)) this.lock(p, false);
      }
    }
    this.f++;
    // Ende: Zeit um, alle raus, oder der letzte Uebrige hat schon die meisten Reihen.
    // (Wer als Letzter uebrig ist, aber hinten liegt, darf bis zum Schluss aufholen.)
    const alive = this.pl.filter((p) => p.alive);
    const best = Math.max(0, ...this.pl.filter((p) => !p.alive).map((p) => p.lines));
    if (!alive.length || this.f >= MAX_SECONDS * FPS || (alive.length === 1 && alive[0].lines > best)) this.finish();
  }

  lock(p, hard) {
    const pc = p.pc;
    let above = false;
    for (const [cx, cy] of CELLS[pc.type][pc.rot]) {
      const yy = pc.y + cy;
      if (yy < HIDDEN) above = true;
      if (yy >= 0) p.board[yy * COLS + pc.x + cx] = pc.type + 1;
    }
    p.pc = null;
    p.dirty = true;
    const full = clearRows(p.board);
    if (above && !full.length) { this.out(p, "top"); return; }   // Stein ragt oben aus dem Feld
    if (full.length) {
      const n = full.length;
      p.lines += n;
      p.score += SCORE[Math.min(4, n)];
      this.events.push(["clear", p.i, n, full.join(",")]);
      let atk = ATTACK[Math.min(4, n)];
      const cancel = Math.min(atk, p.pending);
      p.pending -= cancel;
      atk -= cancel;
      if (atk > 0) {
        const targets = this.pl.filter((q) => q.alive && q !== p);
        if (targets.length) {
          const tgt = targets[Math.floor(this.r.random() * targets.length)];
          if (!tgt.pending) tgt.due = this.f + GARBAGE_DELAY;
          tgt.pending += atk;
          p.sent += atk;
          this.events.push(["atk", p.i, tgt.i, atk]);
        }
      }
    } else if (p.pending > 0) {
      const g = Math.min(p.pending, GARBAGE_CHUNK);
      p.pending -= g;
      p.due = this.f + (p.pending ? CHUNK_GAP : GARBAGE_DELAY);
      if (!this.addGarbage(p, g)) return;
    } else {
      this.events.push([hard ? "drop" : "lock", p.i]);
    }
    this.spawn(p);
  }

  // g Muellreihen (mit einem Loch) von unten einschieben; false, wenn der Spieler dadurch raus ist
  addGarbage(p, g) {
    // raus, wenn dadurch Bloecke ueber den sichtbaren Rand geschoben wuerden (nie unsichtbare Bloecke)
    let overflow = false;
    for (let k = 0; k < (HIDDEN + g) * COLS; k++) if (p.board[k]) { overflow = true; break; }
    p.board.copyWithin(0, g * COLS);
    const hole = this.r.int(0, COLS - 1);
    for (let y = ROWS - g; y < ROWS; y++) for (let x = 0; x < COLS; x++) p.board[y * COLS + x] = x === hole ? 0 : GARBAGE;
    p.dirty = true;
    this.events.push(["garb", p.i, g]);
    if (p.pc) {   // fallender Stein wird mit angehoben
      let lift = 0;
      while (lift <= g && !fits(p.board, p.pc.type, p.pc.rot, p.pc.x, p.pc.y - lift)) lift++;
      if (lift > g) overflow = true;
      else p.pc.y -= lift;
    }
    if (overflow) { this.out(p, "trash"); return false; }
    return true;
  }

  spawn(p) {
    const type = this.pieceAt(p.idx++);
    const pc = spawnPiece(type);
    if (!fits(p.board, type, 0, pc.x, pc.y)) { this.out(p, "top"); return; }
    p.pc = pc;
    p.n++;
    p.plan = null;
  }

  out(p, why = "top") {
    p.why = why;
    p.alive = false;
    p.pc = null;
    p.dirty = true;
    p.outAt = this.f;
    this.outOrder.push(p.i);
    this.events.push(["out", p.i, why]);
  }

  // Rangfolge: Punkte; bei Gleichstand wer laenger dabei war
  finish() {
    const life = (p) => (p.alive ? 1e9 : p.outAt);
    this.ranking = [...this.pl].sort((a, b) => b.score - a.score || life(b) - life(a) || b.lines - a.lines).map((p) => p.i);
    this.over = true;
  }

  // ---- Bots: bewerten jede Lage und Drehung, schieben den Stein dann Schritt fuer Schritt hin
  botStep(p) {
    const skill = this.bots[p.i].skill, pc = p.pc;
    if (!pc) return;
    if (!p.plan) {
      p.plan = this.plan(p, skill) || { rot: pc.rot, x: pc.x };
      p.wait = Math.round(16 - 10 * skill) + this.r.int(0, 6);
      p.soft = false;
      p.tries = 0;
      p.done = false;
    }
    if (p.done || p.wait-- > 0) return;
    p.wait = Math.max(1, Math.round(5 - 3.5 * skill) + this.r.int(0, 1));
    const pl = p.plan;
    if (++p.tries < 14) {
      if (pc.rot !== pl.rot) { p.queue.push("cw"); return; }
      if (pc.x < pl.x) { p.queue.push("r"); return; }
      if (pc.x > pl.x) { p.queue.push("l"); return; }
    }
    p.done = true;
    if (this.r.random() < 0.25 + 0.5 * skill) p.queue.push("h");
    else p.soft = true;
  }

  plan(p, skill) {
    const pc = p.pc, base = evalBoard(p.board);
    const danger = base.max > 11;
    const opts = [];
    const nrot = NAMES[pc.type] === "O" ? 1 : 4;
    const b = new Uint8Array(COLS * ROWS);
    for (let rot = 0; rot < nrot; rot++) {
      for (let x = -2; x < COLS; x++) {
        if (!fits(p.board, pc.type, rot, x, pc.y)) continue;
        const y = landY(p.board, { type: pc.type, rot, x, y: pc.y });
        b.set(p.board);
        for (const [cx, cy] of CELLS[pc.type][rot]) if (y + cy >= 0) b[(y + cy) * COLS + x + cx] = 1;
        const full = clearRows(b).length;
        const e = evalBoard(b);
        let score = -0.51 * e.agg - 3.6 * e.holes - 0.18 * e.bump + 0.76 * full * (full >= 2 ? 1.6 : 1) - (danger ? 0.4 * e.max : 0);
        score += this.r.gauss(0, (1 - skill) * 2.2);
        opts.push({ score, rot, x });
      }
    }
    if (!opts.length) return null;
    opts.sort((a, c) => c.score - a.score);
    const stress = 0.04 + (1 - skill) * 0.12 + this.t * 0.0005;
    if (this.r.random() < stress && opts.length > 2) return opts[this.r.int(1, Math.min(4, opts.length - 1))];
    return opts[0];
  }

  stats() { return this.pl.map((p) => `${p.lines} LINES`); }

  // Kompakter Zustand: Bretter nur, wenn sie sich geaendert haben
  snapshot() {
    const b = {};
    for (const p of this.pl) if (p.dirty) { b[p.i] = encodeBoard(p.board); p.dirty = false; }
    return {
      f: this.f,
      p: this.pl.map((p) => [p.alive ? 1 : 0, p.pc ? p.pc.type : -1, p.pc ? p.pc.rot : 0, p.pc ? p.pc.x : 0, p.pc ? p.pc.y : 0,
        p.lines, p.pending, p.ack, this.pieceAt(p.idx), p.n, p.score]),
      b,
      e: this.events,
    };
  }
}
