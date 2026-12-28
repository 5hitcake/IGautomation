// LAVA CLIMB im Browser: Stick seitwaerts (stufenlos) = laufen/steuern, JUMP-Knopf = springen.
import { makePlatforms, FPS } from "./lavaclimb.js";
import { FIELD_H } from "./sumo.js";
import { drawLava } from "./render_lava.js";
import { sfx } from "./sound.js";

export class LavaClient {
  constructor() { this.world = null; this.fx = { cam: -36, gone: new Set(), cracking: new Set(), pops: [], breakAt: new Map() }; this.st = null; this.prev = null; this.endText = "KO!"; this.lastX = 0; this.sentAt = 0; }

  decode(m) {
    if (!this.world || this.world.seed !== m.s) { this.world = makePlatforms(m.s); this.world.seed = m.s; }
    return {
      f: m.f, lava: m.lava / 10,
      p: m.p.map(([x, y, vy, alive, air, squash, h]) => ({ x: x / 10, y: y / 10, vy, alive: !!alive, air: !!air, squash, h })),
    };
  }

  onSnap(match, st, m) {
    const seat = match.seat, fx = this.fx;
    for (const [k, left] of m.b) fx.breakAt.set(k, st.f + left);
    fx.cracking = new Set(); 
    for (const [k, at] of fx.breakAt) { if (st.f >= at) fx.gone.add(k); else fx.cracking.add(k); }
    for (const e of m.e) {
      const [type, a] = e;
      if (type === "jump" && a === seat) sfx("rot");
      if (type === "land" && a === seat) sfx("lock");
      if (type === "spring") sfx("send");
      if (type === "fall" && a === seat) sfx("drop");
      if (type === "out") { fx.pops.push({ f: st.f, x: e[2], y: st.lava }); if (a === seat) { sfx("lose"); navigator.vibrate?.(200); } else sfx("splash"); }
    }
    fx.pops = fx.pops.filter((p) => st.f - p.f < 30);
    st.at = performance.now();
    this.prev = this.st; this.st = st;
    this.endText = st.p.filter((p) => p.alive).length ? "WINNER!" : "KO!";
  }

  view(now) {
    const a = this.prev, b = this.st;
    if (!a || !b || b.f <= a.f) return b;
    const k = Math.min(0.05, (now - b.at) / 1000) * FPS / (b.f - a.f);
    return { ...b, lava: b.lava + (b.lava - a.lava) * k, p: b.p.map((p, i) => ({ ...p, x: p.x + (p.x - a.p[i].x) * k, y: p.y + (p.y - a.p[i].y) * k })) };
  }

  draw(ctx, match, now, t) {
    if (!this.st) return;
    const st = this.view(now), fx = this.fx;
    const me = st.p[match.seat];
    const alive = st.p.filter((p) => p.alive);
    const focus = me && me.alive ? me.y : alive.length ? Math.max(...alive.map((p) => p.y)) : st.lava;
    const want = Math.min(Math.max(focus - 110, st.lava - 36), focus - 40);
    fx.cam += (want - fx.cam) * 0.15;
    drawLava(ctx, st, match.slots, match.seat, t, fx, this.world);
  }

  sendInput(match, now) {
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1) return;
    const inp = match.input;
    const x = Math.round(inp.x * 20) / 20;
    if (x !== this.lastX && now - this.sentAt > 30) { this.lastX = x; this.sentAt = now; match.ws.send(JSON.stringify({ t: "in", x })); }
    if (inp.dash) { inp.dash = false; match.ws.send(JSON.stringify({ t: "in", j: 1 })); }
  }
}
