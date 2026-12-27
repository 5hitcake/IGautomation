// BLOCK STACK im Browser: eigener Stein wird sofort vorhergesagt (Eingaben werden lokal angewendet
// und erst verworfen, wenn der Server sie bestaetigt hat), Joystick -> Aktionen mit Wiederholung.
import { COLS, ROWS, FPS, MAX_SECONDS, act, landY, decodeBoard } from "./blockstack.js";
import { drawStack } from "./render_stack.js";
import { sfx } from "./sound.js";

const DAS_MS = 170, ARR_MS = 50;

export class StackClient {
  constructor() {
    this.boards = [0, 1, 2, 3].map(() => new Uint8Array(COLS * ROWS));
    this.log = [];          // noch nicht bestaetigte Aktionen {q, a}
    this.q = 0;
    this.unsent = [];
    this.sent = 0;
    this.soft = false;
    this.lastSoft = false;
    this.das = { dir: 0, next: 0 };
    this.hardArmed = true;
    this.fx = { clears: [], pops: [], shake: 0 };
    this.outWhy = {};
    this.st = null;
    this.endText = "KO!";
  }

  decode(m) {
    for (const [i, s] of Object.entries(m.b || {})) this.boards[i] = decodeBoard(s);
    const p = m.p.map(([alive, type, rot, x, y, lines, pending, ack, next, n, score]) => ({ alive: !!alive, type, rot, x, y, lines, pending, ack, next, n, score: score || 0 }));
    return { f: m.f, p, boards: this.boards };
  }

  onSnap(match, st, m) {
    const seat = match.seat;
    const mine = st.p[seat];
    if (mine) this.log = this.log.filter((e) => e.q > mine.ack);
    for (const [type, a, b, c] of m.e) {
      if (type === "clear" && a === seat) { this.fx.clears.push({ f: st.f, rows: String(c).split(",").map(Number) }); sfx(b >= 4 ? "power" : "clear"); }
      if (type === "atk") {
        this.fx.pops.push({ f: st.f, from: a, to: b, n: c });
        if (b === seat) { this.fx.shake = st.f; sfx("hit"); navigator.vibrate?.(60); }
        if (a === seat) sfx("send");
      }
      if (type === "garb" && a === seat) { this.fx.shake = st.f; sfx("garb"); }
      if (type === "lock" && a === seat) sfx("lock");
      if (type === "out") { this.outWhy[a] = b; sfx(a === seat ? "lose" : "splash"); if (a === seat) navigator.vibrate?.(200); }
    }
    this.fx.clears = this.fx.clears.filter((c) => st.f - c.f < 10);
    this.fx.pops = this.fx.pops.filter((c) => st.f - c.f < 45);
    const btn = document.querySelector("#dash");
    if (btn && mine) { btn.classList.toggle("ready", false); btn.classList.toggle("cooling", !mine.alive); }
    this.st = st;
    const alive = st.p.filter((p) => p.alive).length;
    this.endText = st.f >= MAX_SECONDS * FPS - 1 ? "TIME!" : alive ? "FINISH!" : "KO!";
  }

  // eigener Stein = Server-Stand + noch unbestaetigte Eingaben
  myPiece(seat) {
    const sp = this.st?.p[seat];
    if (!sp || !sp.alive || sp.type < 0) return null;
    const pc = { type: sp.type, rot: sp.rot, x: sp.x, y: sp.y };
    const board = this.boards[seat];
    for (const e of this.log) {
      if (e.a === "h") { pc.y = landY(board, pc); pc.dropped = true; break; }
      act(board, pc, e.a);
    }
    return pc;
  }

  draw(ctx, match, now, t) {
    if (!this.st) return;
    this.fx.outWhy = this.outWhy;
    drawStack(ctx, this.st, match.slots, match.seat, t, this.fx, match.phase === "play" || match.phase === "countdown" ? this.myPiece(match.seat) : null);
  }

  push(match, a) {
    const before = this.myPiece(match.seat);
    if (!before || before.dropped) return;
    this.log.push({ q: ++this.q, a });
    this.unsent.push(a);
    if (a === "h") { sfx("drop"); navigator.vibrate?.(15); return; }
    const after = this.myPiece(match.seat);
    if (after.x !== before.x || after.rot !== before.rot) sfx(a === "l" || a === "r" ? "move" : "rot");
  }

  sendInput(match, now) {
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1) return;
    const inp = match.input;
    const x = inp.x, y = inp.y;
    let dir = 0;
    if (Math.abs(x) > 0.45 && Math.abs(x) >= Math.abs(y) * 0.8) dir = x > 0 ? 1 : -1;
    const down = y > 0.5 && y > Math.abs(x);
    const up = y < -0.7 && -y > Math.abs(x) * 1.2;
    if (dir !== this.das.dir) {
      this.das.dir = dir;
      if (dir) { this.push(match, dir > 0 ? "r" : "l"); this.das.next = now + DAS_MS; }
    } else if (dir && now >= this.das.next) {
      this.push(match, dir > 0 ? "r" : "l");
      this.das.next = now + ARR_MS;
    }
    if (inp.dash) { inp.dash = false; this.push(match, "cw"); }
    if (inp.acts?.length) { for (const a of inp.acts) this.push(match, a); inp.acts.length = 0; }
    if (up && this.hardArmed) { this.hardArmed = false; this.push(match, "h"); }
    if (y > -0.3) this.hardArmed = true;
    this.soft = down;
    const softChanged = this.soft !== this.lastSoft;
    if ((this.unsent.length && now - this.sent > 30) || softChanged || now - this.sent > 250) {
      match.ws.send(JSON.stringify({ t: "in", a: this.unsent, q: this.q, s: this.soft ? 1 : 0 }));
      this.unsent = [];
      this.sent = now;
      this.lastSoft = this.soft;
    }
  }
}
