// LIGHT SNAKES im Browser: Stick-Richtung -> Richtungswunsch an den Server, BOOST-Knopf.
// Der Server rechnet; der Browser zeichnet den letzten Stand (Schlangen fahren in Feld-Schritten).
import { COLS, ROWS, decodeGrid } from "./snakes.js";
import { drawSnakes } from "./render_snakes.js";
import { sfx } from "./sound.js";

export class SnakeClient {
  constructor() {
    this.grid = new Uint8Array(COLS * ROWS);
    this.fx = { booms: [], crashBy: null };
    this.st = null;
    this.endText = "KO!";
    this.lastDir = -1;
    this.sent = 0;
  }

  decode(m) {
    if (m.g) this.grid = decodeGrid(m.g);
    for (const [i, x, y] of m.c) this.grid[y * COLS + x] = i + 1;
    const h = m.h.map(([x, y, d, alive, boost, cd, len]) => ({ x, y, d, alive: !!alive, boost: !!boost, cd, len }));
    return { f: m.f, h, o: m.o, grid: this.grid };
  }

  onSnap(match, st, m) {
    const seat = match.seat;
    for (const [type, a, b] of m.e) {
      if (type === "out") {
        for (let k = 0; k < this.grid.length; k++) if (this.grid[k] === a + 1) this.grid[k] = 9;
        const h = st.h[a];
        this.fx.booms.push({ f: st.f, x: h.x, y: h.y, i: a });
        if (a === seat) { this.fx.crashBy = b >= 0 ? match.slots[b]?.name : null; sfx("lose"); navigator.vibrate?.(200); } else sfx("splash");
      }
      if (type === "power") sfx("power");
      if (type === "boost" && a === seat) sfx("dash");
    }
    this.fx.booms = this.fx.booms.filter((e) => st.f - e.f < 25);
    const mine = st.h[seat];
    if (mine) { const btn = document.querySelector("#dash"); btn.classList.toggle("ready", mine.alive && mine.cd === 0); btn.classList.toggle("cooling", !mine.alive || mine.cd > 0); }
    this.st = st;
    this.endText = st.h.some((h) => h.alive) ? "WINNER!" : "KO!";
  }

  draw(ctx, match, now, t) { if (this.st) drawSnakes(ctx, this.st, match.slots, match.seat, t, this.fx); }

  sendInput(match, now) {
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1) return;
    const inp = match.input;
    let d = -1;
    if (Math.hypot(inp.x, inp.y) > 0.45) d = Math.abs(inp.x) > Math.abs(inp.y) ? (inp.x > 0 ? 1 : 3) : (inp.y > 0 ? 2 : 0);
    const msg = {};
    if (d >= 0 && d !== this.lastDir) msg.d = d;
    if (inp.dash) { inp.dash = false; msg.b = 1; }
    if (d < 0) this.lastDir = -1;
    if (msg.d === undefined && !msg.b) return;
    if (msg.d !== undefined) this.lastDir = d;
    match.ws.send(JSON.stringify({ t: "in", ...msg }));
    this.sent = now;
  }
}
