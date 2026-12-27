// QUAD PONG zeichnen. Das Feld wird so gedreht, dass die eigene Wand immer unten ist.
import { SIZE, CORNER, PAD_LEN, PAD_T, MAX_SECONDS, FPS } from "./quadpong.js";
import { W, H } from "./sumo.js";
import { rect, frame, text, topBar, strip, lighten, darken, hex, BG, INK, GOLD, GREY, WHITE } from "./render.js";

export const AX0 = 4, AY0 = 66;
// Feld -> Bildschirm fuer Sitz s (eigene Seite unten); echte Drehungen, keine Spiegelung
export function view(seat) {
  const S = SIZE;
  const f = [(x, y) => [x, y], (x, y) => [S - x, S - y], (x, y) => [y, S - x], (x, y) => [S - y, x]][seat] || ((x, y) => [x, y]);
  return (x, y) => { const [vx, vy] = f(x, y); return [AX0 + vx, AY0 + vy]; };
}
// Richtung "rechts auf dem Bildschirm" entlang der eigenen Seite
export const SCREEN_SIGN = [1, -1, 1, -1];

function box(ctx, T, x0, y0, x1, y1, col) {
  const [a, b] = T(x0, y0), [c, d] = T(x1, y1);
  rect(ctx, Math.round(Math.min(a, c)), Math.round(Math.min(b, d)), Math.round(Math.max(a, c)), Math.round(Math.max(b, d)), col);
}

function sideBox(side, lo, hi, depth0, depth1) {
  // Rechteck an einer Seite im Feld: entlang lo..hi, Tiefe depth0..depth1 (0 = auf der Linie, positiv = ins Feld)
  const S = SIZE;
  if (side === 0) return [lo, S - depth1, hi, S - depth0];
  if (side === 1) return [lo, depth0, hi, depth1];
  if (side === 2) return [depth0, lo, depth1, hi];
  return [S - depth1, lo, S - depth0, hi];
}

export function drawPong(ctx, st, slots, seat, t, fx) {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  const T = view(seat < 0 ? 0 : seat);
  const shake = st.p.some((p) => p.flash > 6) ? ((st.f % 2) * 2 - 1) : 0;
  const X0 = AX0 + shake;
  for (let g = 0; g <= SIZE; g += 16) { rect(ctx, X0 + g, AY0, X0 + g, AY0 + SIZE, "#221c3e"); rect(ctx, X0, AY0 + g, X0 + SIZE, AY0 + g, "#221c3e"); }
  frame(ctx, X0, AY0, X0 + SIZE, AY0 + SIZE, "#463c6e");
  for (let a = 0; a < 64; a++) { const an = a / 64 * Math.PI * 2; rect(ctx, Math.round(X0 + SIZE / 2 + Math.cos(an) * 18), Math.round(AY0 + SIZE / 2 + Math.sin(an) * 18), Math.round(X0 + SIZE / 2 + Math.cos(an) * 18), Math.round(AY0 + SIZE / 2 + Math.sin(an) * 18), "#342c5a"); }
  const Ts = (x, y) => { const [a, b] = T(x, y); return [a + shake, b]; };

  st.p.forEach((p, i) => {   // Waende
    const s = slots[i];
    let col = p.alive ? hex(s?.color ?? i) : darken(GREY, 0.3);
    if (p.flash && Math.floor(t * 20) % 2) col = WHITE;
    const [x0, y0, x1, y1] = sideBox(i, CORNER, SIZE - CORNER, -4, -2);
    box(ctx, Ts, x0, y0, x1, y1, col);
  });
  for (let c = 0; c < 4; c++) {   // Ecken
    const cx = X0 + (c % 2) * SIZE, cy = AY0 + (c >> 1) * SIZE, sx = c % 2 ? -1 : 1, sy = c >> 1 ? -1 : 1;
    for (let k = 0; k <= CORNER; k++) rect(ctx, Math.min(cx, cx + sx * (CORNER - k)), cy + sy * k, Math.max(cx, cx + sx * (CORNER - k)), cy + sy * k, k === 0 || k === CORNER ? "#7870aa" : "#463c6e");
  }
  st.p.forEach((p, i) => {   // Schlaeger
    if (!p.alive) return;
    const pad = i === seat && fx.myPad != null ? fx.myPad : p.pad;
    const col = hex(slots[i]?.color ?? i);
    const [x0, y0, x1, y1] = sideBox(i, pad - PAD_LEN / 2, pad + PAD_LEN / 2, 1, PAD_T);
    const [a0, b0, a1, b1] = sideBox(i, pad - PAD_LEN / 2 - 1, pad + PAD_LEN / 2 + 1, 0, PAD_T + 1);
    box(ctx, Ts, a0, b0, a1, b1, INK);
    box(ctx, Ts, x0, y0, x1, y1, p.smash ? (Math.floor(t * 12) % 2 ? GOLD : WHITE) : col);
    if (p.smash) { const [g0, h0, g1, h1] = sideBox(i, pad - PAD_LEN / 2, pad + PAD_LEN / 2, PAD_T + 2, PAD_T + 2); box(ctx, Ts, g0, h0, g1, h1, GOLD); }
  });
  for (const b of st.b) {   // Baelle mit Spur
    const col = b.owner >= 0 ? hex(slots[b.owner]?.color ?? b.owner) : WHITE;
    (fx.trails[b.id] || []).forEach(([x, y], k, arr) => {
      const [vx, vy] = Ts(x, y), a = 1 - (k + 1) / (arr.length + 1);
      rect(ctx, Math.round(vx) - 1, Math.round(vy) - 1, Math.round(vx) + 1, Math.round(vy) + 1, darken(col, 1 - a * 0.8));
    });
    const [vx, vy] = Ts(b.x, b.y), x = Math.round(vx), y = Math.round(vy);
    rect(ctx, x - 3, y - 3, x + 3, y + 3, b.smash ? GOLD : INK);
    rect(ctx, x - 2, y - 2, x + 2, y + 2, lighten(col, 0.3));
    rect(ctx, x - 1, y - 1, x - 1, y - 1, WHITE);
  }
  // Namen und Leben neben den Waenden (nach Bildschirm-Lage)
  st.p.forEach((p, i) => {
    const s = slots[i];
    if (!s) return;
    const [mx, my] = T(...[[SIZE / 2, SIZE], [SIZE / 2, 0], [0, SIZE / 2], [SIZE, SIZE / 2]][i]);
    const col = p.alive ? hex(s.color) : GREY;
    const hearts = p.alive ? "♥".repeat(p.lives) : "OUT";
    const name = i === seat ? "YOU" : s.name.slice(0, 8);
    if (my > AY0 + SIZE - 1) text(ctx, W / 2, AY0 + SIZE + 8, `${name} ${hearts}`, i === seat ? GOLD : col, { center: true });
    else if (my < AY0 + 1) text(ctx, W / 2, AY0 - 16, `${name} ${hearts}`, col, { center: true });
    else if (mx < AX0 + 1) { text(ctx, AX0, AY0 - 28, name, col); text(ctx, AX0, AY0 + SIZE + 20, hearts, col); }
    else { text(ctx, W - 4 - name.length * 6, AY0 - 28, name, col); text(ctx, W - 4 - hearts.length * 6, AY0 + SIZE + 20, hearts, col); }
  });
  const me = st.p[seat];
  if (me && !me.alive) {
    rect(ctx, AX0 + 30, AY0 + 70, AX0 + SIZE - 30, AY0 + 100, INK);
    text(ctx, W / 2, AY0 + 76, "YOU'RE OUT", "#ff6a6a", { scale: 2, center: true });
  } else if (st.f < 75) text(ctx, W / 2, AY0 + SIZE / 2 + 26, "YOUR WALL IS AT THE BOTTOM", WHITE, { center: true, shadow: INK });
  const sec = Math.max(0, MAX_SECONDS - Math.floor(st.f / FPS));
  topBar(ctx, "QUAD PONG", `BALLS ${st.b.length}  ${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`);
  strip(ctx, slots, seat, st.p.map((p) => (p.alive ? "♥".repeat(p.lives) : "OUT")));
}
