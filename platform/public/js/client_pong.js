// QUAD PONG im Browser: eigener Schlaeger wird sofort lokal bewegt (Steuerkreuz ← →) und die Position
// an den Server geschickt; Baelle werden mit ihrer Geschwindigkeit fluessig weitergefuehrt.
import { HUMAN_PAD, PAD_SPEED, clampPad } from "./quadpong.js";
import { drawPong, SCREEN_SIGN } from "./render_pong.js";
import { sfx } from "./sound.js";

export class PongClient {
  constructor() {
    this.st = null;
    this.fx = { trails: {}, myPad: null };
    this.endText = "KO!";
    this.last = 0; this.sentPad = null; this.sentAt = 0;
  }

  decode(m) {
    return {
      f: m.f,
      p: m.p.map(([pad, lives, alive, flash, smash, cd]) => ({ pad: pad / 10, lives, alive: !!alive, flash, smash: !!smash, cd })),
      b: m.b.map(([id, x, y, vx, vy, owner, smash]) => ({ id, x: x / 10, y: y / 10, vx, vy, owner, smash: !!smash })),
    };
  }

  onSnap(match, st, m) {
    const seat = match.seat;
    for (const [type, a, b] of m.e) {
      if (type === "hit") sfx(b ? "dash" : "hit");
      if (type === "wall") sfx("move");
      if (type === "spawn") sfx("power");
      if (type === "miss" || type === "out") {
        if (a === seat) { sfx("lose"); navigator.vibrate?.(type === "out" ? 200 : 80); } else sfx("splash");
      }
    }
    const mine = st.p[seat];
    if (mine) {
      if (this.fx.myPad == null || !mine.alive) this.fx.myPad = mine.pad;
      const btn = document.querySelector("#dash");
      btn.classList.toggle("ready", mine.alive && mine.cd === 0);
      btn.classList.toggle("cooling", !mine.alive || mine.cd > 0);
    }
    st.at = performance.now();
    this.st = st;
    this.endText = st.p.filter((p) => p.alive).length === 1 ? "WINNER!" : "TIME!";
  }

  view(now) {
    const el = Math.min(0.08, (now - this.st.at) / 1000);
    const b = this.st.b.map((q) => ({ ...q, x: q.x + q.vx * el, y: q.y + q.vy * el }));
    for (const q of b) {
      const tr = (this.fx.trails[q.id] ||= []);
      tr.unshift([q.x, q.y]); if (tr.length > 6) tr.pop();
    }
    for (const id of Object.keys(this.fx.trails)) if (!b.some((q) => String(q.id) === id)) delete this.fx.trails[id];
    return { ...this.st, b };
  }

  draw(ctx, match, now, t) { if (this.st) drawPong(ctx, this.view(now), match.slots, match.seat, t, this.fx); }

  sendInput(match, now) {
    const dt = Math.min(0.05, (now - (this.last || now)) / 1000);
    this.last = now;
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1 || this.fx.myPad == null) return;
    const seat = match.seat, inp = match.input;
    if (inp.padTo != null) this.fx.myPad = clampPad(inp.padTo);   // Schieberegler: Daumen = Schlaeger
    else {   // Tastatur: Pfeile bewegen mit festem Tempo
      const dir = Math.max(-1, Math.min(1, inp.x));
      this.fx.myPad = clampPad(this.fx.myPad + dir * SCREEN_SIGN[seat] * PAD_SPEED * HUMAN_PAD * dt);
    }
    const msg = {};
    if (this.fx.myPad !== this.sentPad && now - this.sentAt > 25) msg.p = Math.round(this.fx.myPad * 10) / 10;
    if (inp.dash) { inp.dash = false; msg.b = 1; }
    if (msg.p === undefined && !msg.b) return;
    if (msg.p !== undefined) { this.sentPad = this.fx.myPad; this.sentAt = now; }
    match.ws.send(JSON.stringify({ t: "in", ...msg }));
  }
}
