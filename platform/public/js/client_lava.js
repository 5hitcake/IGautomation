// LAVA CLIMB im Browser: Stick seitwaerts (stufenlos) = laufen/steuern, JUMP-Knopf = springen.
// Die eigene Figur wird auf dem Handy vorausberechnet (gleiche Physik wie auf dem Server), damit Springen
// und Laufen sofort passieren; das Handy meldet die Position, der Server prueft sie auf Plausibilitaet.
import { makePlatforms, moveJumper, AIR_SPEED, CRUMBLE_FRAMES, FPS } from "./lavaclimb.js";
import { drawLava } from "./render_lava.js";
import { sfx } from "./sound.js";

export class LavaClient {
  constructor() {
    this.world = null; this.st = null; this.prev = null; this.endText = "KO!";
    this.fx = { cam: -36, gone: new Set(), cracking: new Set(), pops: [], breakAt: new Map() };
    this.me = null; this.lf = 0; this.acc = 0; this.last = 0; this.lastX = 0; this.sentAt = 0; this.off = 0;
  }

  decode(m) {
    if (!this.world || this.world.seed !== m.s) { this.world = makePlatforms(m.s); this.world.seed = m.s; }
    return {
      f: m.f, lava: m.lava / 10,
      p: m.p.map(([x, y, vy, alive, air, squash, h, on]) => ({ x: x / 10, y: y / 10, vy, alive: !!alive, air: !!air, squash, h, on: on >= 0 ? on : null })),
    };
  }

  onSnap(match, st, m) {
    const seat = match.seat, fx = this.fx;
    for (const [k, left] of m.b) fx.breakAt.set(k, st.f + left);
    for (const e of m.e) {
      const [type, a] = e;
      if (a === seat && this.me && type !== "out") continue;   // eigene Geraeusche kommen aus der Vorhersage
      if (type === "spring") sfx("send");
      if (type === "out") { fx.pops.push({ f: st.f, x: e[2], y: st.lava }); if (a === seat) { sfx("lose"); navigator.vibrate?.(200); this.me = null; this.dead = true; } else sfx("splash"); }
    }
    fx.pops = fx.pops.filter((p) => st.f - p.f < 30);
    st.at = performance.now();
    this.prev = this.st; this.st = st;
    this.endText = st.p.some((p) => p.alive) ? "TIME!" : "KO!";
    // Vorhersage starten bzw. abgleichen
    const sp = st.p[seat];
    if (match.phase === "play" && sp && sp.alive && !this.dead) {
      if (!this.me || Math.abs(this.lf - st.f) > 12) { this.lf = st.f; }
      if (!this.me) this.me = { i: seat, x: sp.x, y: sp.y, vy: sp.vy, on: sp.on, coyote: 0, jumpReq: -99, squash: 0, wait: 0 };
      else if (Math.hypot(sp.x - this.me.x, sp.y - this.me.y) > 40) this.off++;
      else this.off = 0;
      if (this.off > 6) { Object.assign(this.me, { x: sp.x, y: sp.y, vy: sp.vy, on: sp.on }); this.off = 0; }   // Server hat abgelehnt: zurueck
    }
  }

  // ein Vorhersage-Schritt der eigenen Figur (30 pro Sekunde, wie der Server)
  tick(match) {
    const me = this.me, fx = this.fx, lf = this.lf;
    const w = {
      plats: this.world.plats, byRow: this.world.byRow, f: lf, t: lf / FPS,
      gone: (k) => fx.breakAt.has(k) && lf >= fx.breakAt.get(k),
      crack: (k) => { if (!fx.breakAt.has(k)) fx.breakAt.set(k, lf + CRUMBLE_FRAMES); },
      emit: ([type]) => {
        if (type === "jump") sfx("rot");
        if (type === "land") sfx("lock");
        if (type === "spring") sfx("send");
        if (type === "fall") sfx("drop");
      },
      landWait() {}, botJump() {}, airTarget() {},
    };
    const inp = match.input;
    if (inp.dash) { inp.dash = false; me.jumpReq = lf; if (match.ws?.readyState === 1) match.ws.send(JSON.stringify({ t: "in", j: 1 })); }
    let ix = Math.max(-1, Math.min(1, inp.x));
    if (inp.slide) {   // Schieberegler: noch offenen Daumenweg mit hoechstens Lauftempo abarbeiten
      const step = AIR_SPEED / FPS;
      ix = Math.max(-1, Math.min(1, inp.slide / step));
      inp.slide -= ix * step;
      if (Math.abs(inp.slide) < 0.05) inp.slide = 0;
    }
    this.ix = ix;   // fuer den Server-Ersatz ohne eigene Positionsmeldung
    moveJumper(me, ix, w);
    me.squash = Math.max(0, me.squash - 1);
    this.lf++;
    if (match.ws?.readyState === 1) match.ws.send(JSON.stringify({ t: "in", s: [Math.round(me.x * 10), Math.round(me.y * 10), Math.round(me.vy), me.on ?? -1] }));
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
    fx.cracking = new Set();
    const lf = this.me ? this.lf : st.f;
    for (const [k, at] of fx.breakAt) { if (lf >= at) fx.gone.add(k); else fx.cracking.add(k); }
    if (this.me) {   // eigene Figur aus der Vorhersage zeichnen
      const sp = st.p[match.seat];
      st.p = st.p.map((p, i) => (i === match.seat ? { ...sp, x: this.me.x, y: this.me.y, vy: this.me.vy, air: this.me.on === null, squash: this.me.squash } : p));
      st.f = this.lf;
    }
    const me = st.p[match.seat];
    const alive = st.p.filter((p) => p.alive);
    const focus = me && me.alive ? me.y : alive.length ? Math.max(...alive.map((p) => p.y)) : st.lava;
    const want = Math.min(Math.max(focus - 110, st.lava - 36), focus - 40);
    fx.cam += (want - fx.cam) * 0.15;
    drawLava(ctx, st, match.slots, match.seat, t, fx, this.world);
  }

  sendInput(match, now) {
    const dt = Math.min(0.1, (now - (this.last || now)) / 1000); this.last = now;
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1) return;
    const inp = match.input;
    if (this.me) {
      this.acc += dt;
      while (this.acc >= 1 / FPS) { this.acc -= 1 / FPS; this.tick(match); }
    } else if (inp.dash) { inp.dash = false; match.ws.send(JSON.stringify({ t: "in", j: 1 })); }
    const x = Math.round((this.me ? this.ix ?? 0 : inp.x) * 20) / 20;
    if (x !== this.lastX && now - this.sentAt > 30) { this.lastX = x; this.sentAt = now; match.ws.send(JSON.stringify({ t: "in", x })); }
  }
}
