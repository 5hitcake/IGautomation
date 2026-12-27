// BOMB GRID im Browser: Steuerkreuz halten = laufen (loslassen = am naechsten Feld stehen bleiben),
// BOMB-Knopf legt eine Bombe. Positionen werden zwischen Server-Staenden fluessig weitergefuehrt.
import { GC, FPS } from "./bombgrid.js";
import { drawBomb } from "./render_bomb.js";
import { sfx } from "./sound.js";

const ITEM_TXT = { bomb: ["+BOMB", "#9a9aff"], fire: ["+FIRE", "#ffb070"], speed: ["+SPEED", "#7cf29a"] };

export class BombClient {
  constructor() { this.grid = null; this.fx = { pops: [] }; this.st = null; this.prev = null; this.endText = "KO!"; }

  decode(m) {
    if (m.g) this.grid = Uint8Array.from(m.g, (c) => c.charCodeAt(0) - 48);
    return {
      f: m.f, grid: this.grid, b: m.b, l: m.l, i: m.i,
      p: m.p.map(([x, y, d, alive, bombs, fire, speed]) => ({ x: x / 100, y: y / 100, d, alive: !!alive, bombs, fire, speed: speed / 10 })),
    };
  }

  onSnap(match, st, m) {
    const seat = match.seat;
    for (const e of m.e) {
      const [type, a] = e;
      if (type === "boom") { sfx("splash"); navigator.vibrate?.(20); }
      if (type === "fuse" && a === seat) sfx("drop");
      if (type === "item") { const [txt, col] = ITEM_TXT[e[2]]; this.fx.pops.push({ f: st.f, x: e[3], y: e[4], txt, col }); if (a === seat) sfx("power"); }
      if (type === "out") { if (a === seat) { sfx("lose"); navigator.vibrate?.(200); } else sfx("hit"); }
      if (type === "drop") sfx("lock");
    }
    this.fx.pops = this.fx.pops.filter((p) => st.f - p.f < 26);
    const mine = st.p[seat];
    if (mine) { const btn = document.querySelector("#dash"); btn.classList.toggle("ready", mine.alive && mine.bombs > 0); btn.classList.toggle("cooling", !mine.alive || mine.bombs === 0); }
    st.at = performance.now();
    this.prev = this.st; this.st = st;
    this.endText = st.p.some((p) => p.alive) ? "WINNER!" : "KO!";
  }

  view(now) {
    const a = this.prev, b = this.st;
    if (!a || !b || b.f <= a.f) return b;
    const k = Math.min(0.05, (now - b.at) / 1000) * FPS / (b.f - a.f);
    const lerp = (pa, pb) => (Math.abs(pb.x - pa.x) + Math.abs(pb.y - pa.y) > 0.6 ? pb : { ...pb, x: pb.x + (pb.x - pa.x) * k, y: pb.y + (pb.y - pa.y) * k });
    return { ...b, p: b.p.map((p, i) => lerp(a.p[i], p)) };
  }

  draw(ctx, match, now, t) { if (this.st) drawBomb(ctx, this.view(now), match.slots, match.seat, t, this.fx); }

  sendInput(match) {
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1) return;
    const inp = match.input;
    for (const d of inp.turns.splice(0)) match.ws.send(JSON.stringify({ t: "in", d }));
    if (inp.dash) { inp.dash = false; match.ws.send(JSON.stringify({ t: "in", b: 1 })); }
  }
}
void GC;
