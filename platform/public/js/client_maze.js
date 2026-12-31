// COIN MAZE im Browser: Steuerkreuz -> Wunschrichtung (der Server merkt sie sich bis zur naechsten
// Abzweigung), SPRINT-Knopf. Positionen werden zwischen zwei Server-Staenden fluessig weitergefuehrt.
import { MC, MR, FPS, DIRS } from "./coinmaze.js";
import { drawMaze } from "./render_maze.js";
import { sfx } from "./sound.js";

export class MazeClient {
  constructor() {
    this.wall = null; this.coins = null;
    this.fx = { pops: [] };
    this.st = null; this.prev = null;
    this.endText = "TIME!";
  }

  decode(m) {
    if (m.w) this.wall = Uint8Array.from(m.w, (c) => c.charCodeAt(0) - 48);
    if (m.c) this.coins = Uint8Array.from(m.c, (c) => c.charCodeAt(0) - 48);
    return {
      f: m.f, wall: this.wall, coins: this.coins, g: m.g,
      p: m.p.map(([x, y, d, stun, power, score, cd, sprint, safe]) => ({ x: x / 100, y: y / 100, d, stun, power, score, cd, sprint, safe })),
      m: m.m.map(([x, y, d, scared, home]) => ({ x: x / 100, y: y / 100, d, scared, home })),
    };
  }

  onSnap(match, st, m) {
    const seat = match.seat;
    for (const e of m.e) {
      const [type, a] = e;
      if (type === "coin" && a === seat) sfx(e[2] > 1 ? "power" : "move");
      if (type === "gem") sfx("power");
      if (type === "zap") { this.fx.pops.push({ f: st.f, x: e[2] / 10, y: e[3] / 10, txt: "+5" }); sfx("hit"); }
      if (type === "caught") {
        this.fx.pops.push({ f: st.f, x: e[3] / 10, y: e[4] / 10, txt: `-${e[2]}` });
        if (a === seat) { sfx("lose"); navigator.vibrate?.(150); } else sfx("splash");
      }
      if (type === "sprint" && a === seat) sfx("dash");
    }
    this.fx.pops = this.fx.pops.filter((p) => st.f - p.f < 30);
    const mine = st.p[seat];
    if (mine) { const btn = document.querySelector("#dash"); btn.classList.toggle("ready", mine.cd === 0 && !mine.stun); btn.classList.toggle("cooling", mine.cd > 0 || !!mine.stun); }
    st.at = performance.now();
    this.prev = this.st; this.st = st;
  }

  // fluessig: vom letzten Stand aus mit der zuletzt gemessenen Geschwindigkeit weiter (max. 50 ms)
  view(now) {
    const a = this.prev, b = this.st;
    if (!a || !b || b.f <= a.f) return b;
    const k = Math.min(0.05, (now - b.at) / 1000) * FPS / (b.f - a.f);
    const lerp = (pa, pb) => (Math.abs(pb.x - pa.x) + Math.abs(pb.y - pa.y) > 0.6 ? pb : { ...pb, x: pb.x + (pb.x - pa.x) * k, y: pb.y + (pb.y - pa.y) * k });
    return { ...b, p: b.p.map((p, i) => lerp(a.p[i], p)), m: b.m.map((m, i) => lerp(a.m[i], m)) };
  }

  draw(ctx, match, now, t) {
    if (!this.st) return;
    const me = this.st.p[match.seat];
    // gemerkte Richtung als Pfeil zeigen, bis die Figur in diese Richtung laeuft (sofort, ohne auf den Server zu warten)
    if (me && (me.d === this.want && this.st.f > this.wantAt + 3 || me.stun)) this.want = -1;
    this.fx.want = this.want ?? -1;
    drawMaze(ctx, this.view(now), match.slots, match.seat, t, this.fx);
  }

  sendInput(match) {
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1) return;
    const inp = match.input;
    for (const d of inp.turns.splice(0)) { match.ws.send(JSON.stringify({ t: "in", d })); this.want = d; this.wantAt = this.st?.f ?? 0; }
    if (inp.dash) { inp.dash = false; match.ws.send(JSON.stringify({ t: "in", b: 1 })); }
  }
}
void MR; void DIRS; void MC;
