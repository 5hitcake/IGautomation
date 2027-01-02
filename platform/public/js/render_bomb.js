// BOMB GRID zeichnen: Feld mit Saeulen und Kisten, Extras, Bomben mit Zuendschnur, Flammen, Spieler
import { GC, GR, CELL, GX0, GY0, DIRS, FUSE, FLAME, SUDDEN, MAX_SECONDS, FPS, PILLAR, CRATE, CLOSED } from "./bombgrid.js";
import { W, H } from "./sumo.js";
import { rect, frame, text, topBar, strip, lighten, hex, eyes, hat, hatLift, BG, INK, GOLD, WHITE } from "./render.js";
import { unpackLook } from "./looks.js";

function disc(ctx, cx, cy, r, col) {
  for (let y = -r; y <= r; y++) { const w = Math.floor(Math.sqrt(r * r - y * y + r * 0.8)); rect(ctx, cx - w, cy + y, cx + w, cy + y, col); }
}
const ITEM_BG = ["#3c3cc8", "#dc5a1e", "#28aa5a"];

export function drawBomb(ctx, st, slots, seat, t, fx) {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  const g = st.grid;
  if (g) for (let y = 0; y < GR; y++) for (let x = 0; x < GC; x++) {
    const px = GX0 + x * CELL, py = GY0 + y * CELL, v = g[y * GC + x], e = CELL - 1;
    if (v === PILLAR) {
      rect(ctx, px, py, px + e, py + e, "#5c5a78");
      rect(ctx, px, py, px + e, py, "#9694b4"); rect(ctx, px, py, px, py + e, "#9694b4");
      rect(ctx, px, py + e, px + e, py + e, "#323046"); rect(ctx, px + e, py, px + e, py + e, "#323046");
    } else if (v === CLOSED) {
      rect(ctx, px, py, px + e, py + e, "#781e28"); rect(ctx, px, py, px + e, py, "#c84646"); rect(ctx, px + 2, py + 6, px + e - 2, py + 6, "#461018");
    } else {
      rect(ctx, px, py, px + e, py + e, (x + y) % 2 ? "#224a46" : "#1e423f");
      if (v === CRATE) {
        rect(ctx, px + 1, py + 1, px + e - 1, py + e - 1, "#5a361a");
        rect(ctx, px + 2, py + 2, px + e - 2, py + e - 2, "#966032");
        for (let k = 2; k <= e - 2; k++) { rect(ctx, px + k, py + k, px + k, py + k, "#6e4422"); rect(ctx, px + e - k, py + k, px + e - k, py + k, "#6e4422"); }
        rect(ctx, px + 2, py + 1, px + e - 2, py + 1, "#c48c50");
      }
    }
  }
  for (const [x, y, kind] of st.i) {
    const px = GX0 + x * CELL, py = GY0 + y * CELL, cx = px + 6, cy = py + 6;
    let bg = ITEM_BG[kind];
    if (Math.floor(t * 5) % 2) bg = lighten(bg, 0.25);
    rect(ctx, px + 2, py + 2, px + CELL - 3, py + CELL - 3, WHITE);
    rect(ctx, px + 3, py + 3, px + CELL - 4, py + CELL - 4, bg);
    if (kind === 0) { disc(ctx, cx, cy + 1, 2, INK); rect(ctx, cx + 2, cy - 2, cx + 2, cy - 2, GOLD); }
    else if (kind === 1) { for (let k = 0; k < 5; k++) rect(ctx, cx - Math.floor(k / 2), cy - 3 + k, cx + Math.floor(k / 2), cy - 3 + k, GOLD); }
    else { for (let k = -2; k <= 2; k++) { rect(ctx, cx - 3 + (2 - Math.abs(k)), cy + k, cx - 3 + (2 - Math.abs(k)), cy + k, WHITE); rect(ctx, cx + (2 - Math.abs(k)), cy + k, cx + (2 - Math.abs(k)), cy + k, WHITE); } }
  }
  for (const [x, y, age, owner] of st.b) {
    const cx = GX0 + x * CELL + 6, cy = GY0 + y * CELL + 6;
    const pulse = Math.floor(age / Math.max(2, Math.floor((FUSE - age) / 8))) % 2;
    const r = 4 + pulse;
    disc(ctx, cx, cy + 1, r, INK); disc(ctx, cx, cy + 1, r - 1, "#322e46");
    rect(ctx, cx - 2, cy - 1, cx - 2, cy - 1, "#9696be");
    rect(ctx, cx - 1, cy - r - 1, cx + 1, cy - r, hex(slots[owner]?.color ?? owner));
    if (Math.floor(age / 2) % 2) { rect(ctx, cx + 1, cy - r - 3, cx + 1, cy - r - 3, GOLD); rect(ctx, cx + 2, cy - r - 2, cx + 2, cy - r - 2, WHITE); }
  }
  for (const [x, y, left] of st.l) {
    const px = GX0 + x * CELL, py = GY0 + y * CELL, k = left / FLAME, m = Math.round(2 + (1 - k) * 2);
    rect(ctx, px + m - 2, py + m - 2, px + CELL - m + 1, py + CELL - m + 1, "#ff6e1e");
    rect(ctx, px + m, py + m, px + CELL - 1 - m, py + CELL - 1 - m, "#ffdc50");
    if (CELL - 3 - m > m + 2) rect(ctx, px + m + 2, py + m + 2, px + CELL - 3 - m, py + CELL - 3 - m, WHITE);
  }
  st.p.forEach((p, i) => {
    if (!p.alive) return;
    const col = hex(slots[i]?.color ?? i);
    const cx = Math.round(GX0 + p.x * CELL + 6), cy = Math.round(GY0 + p.y * CELL + 6), bob = (Math.floor(t * 8) + i) % 2;
    rect(ctx, cx - 4, cy + 4, cx + 4, cy + 5, "#10282a");
    disc(ctx, cx, cy - bob, 6, INK); disc(ctx, cx, cy - bob, 5, col);
    rect(ctx, cx - 3, cy - 3 - bob, cx - 2, cy - 3 - bob, lighten(col, 0.6));
    const [ex, ey] = DIRS[p.d] || [0, 1];
    const [eye, hi, tint] = unpackLook(slots[i]?.face);
    eyes(ctx, eye, [-1, 1].map((s) => [cx + ex * 2 + (ey || !ex ? s * 2 : 0), cy - 1 - bob + ey]), ex, col);
    hat(ctx, hi, cx, cy - 6 - bob, col, 1, tint);
    text(ctx, Math.min(Math.max(cx, 10), W - 10), cy - 14 - bob - hatLift(slots[i]?.face), i === seat ? "YOU" : String(i + 1), i === seat ? GOLD : col, { center: true, shadow: INK });
  });
  for (const pop of fx.pops) {
    const k = st.f - pop.f;
    if (k < 0 || k > 24) continue;
    text(ctx, Math.min(Math.max(GX0 + pop.x * CELL + 6, 22), W - 22), GY0 + pop.y * CELL - 8 - Math.floor(k / 2), pop.txt, pop.col, { center: true, shadow: INK });
  }
  const me = st.p[seat];
  if (me && !me.alive) {
    rect(ctx, 30, 120, W - 31, 150, INK); frame(ctx, 30, 120, W - 31, 150, "#ff6a6a");
    text(ctx, W / 2, 126, "BOOM! OUT", "#ff6a6a", { scale: 2, center: true });
  }
  const left = SUDDEN - Math.floor(st.f / FPS);
  const right = left > 0 ? `CLOSES 0:${String(left).padStart(2, "0")}` : (Math.floor(t * 3) % 2 ? "HURRY!" : "");
  topBar(ctx, "BOMB GRID", right);
  strip(ctx, slots, seat, st.p.map((p) => (p.alive ? `B${p.bombs} F${p.fire}` : "OUT")));
  void MAX_SECONDS;
}
