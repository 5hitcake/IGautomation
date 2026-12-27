// LIGHT SNAKES zeichnen: ganzes Feld, Spuren in Spielerfarbe, Koepfe mit Nummer, Kugeln, Explosionen
import { COLS, ROWS, CELL, GX0, GY0, DEAD, DIRS, MAX_SECONDS, FPS, speedAt } from "./snakes.js";
import { W, H } from "./sumo.js";
import { rect, frame, text, topBar, strip, lighten, darken, hex, BG, INK, GOLD, GREY, WHITE } from "./render.js";

export function drawSnakes(ctx, st, slots, seat, t, fx) {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  const x1 = GX0 + COLS * CELL, y1 = GY0 + ROWS * CELL;
  const me = st.h[seat];
  const myCol = hex(slots[seat]?.color ?? 0);
  frame(ctx, GX0 - 2, GY0 - 2, x1 + 1, y1 + 1, me?.alive ? darken(myCol, 0.2) : "#5a5090");
  rect(ctx, GX0 - 1, GY0 - 1, x1, y1, "#0e0c1e");
  for (let gx = 0; gx < COLS; gx += 2) for (let gy = 0; gy < ROWS; gy += 2) rect(ctx, GX0 + gx * CELL + 2, GY0 + gy * CELL + 2, GX0 + gx * CELL + 2, GY0 + gy * CELL + 2, "#28244a");

  const cols = slots.map((s) => hex(s?.color ?? 0));
  for (let y = 0; y < ROWS; y++) {
    for (let x = 0; x < COLS; x++) {
      const v = st.grid[y * COLS + x];
      if (!v) continue;
      const px = GX0 + x * CELL, py = GY0 + y * CELL;
      const col = v === DEAD ? "#3e3a58" : darken(cols[v - 1], 0.15);
      rect(ctx, px, py, px + CELL - 1, py + CELL - 1, col);
      if (v !== DEAD) rect(ctx, px + 1, py + 1, px + 2, py + 1, lighten(col, 0.35));
    }
  }
  for (const [ox, oy] of st.o) {
    const cx = GX0 + ox * CELL + 3, cy = GY0 + oy * CELL + 3, r = 3 + (Math.floor(t * 6) % 2);
    for (let k = -r; k <= r; k++) { const w = r - Math.abs(k); rect(ctx, cx - w, cy + k, cx + w, cy + k, GOLD); }
    rect(ctx, cx, cy, cx, cy, WHITE);
  }
  st.h.forEach((h, i) => {
    if (!h.alive) return;
    const px = GX0 + h.x * CELL, py = GY0 + h.y * CELL, col = cols[i];
    if (h.boost) frame(ctx, px - 3, py - 3, px + CELL + 2, py + CELL + 2, Math.floor(t * 12) % 2 ? GOLD : WHITE);
    rect(ctx, px - 1, py - 1, px + CELL, py + CELL, INK);
    rect(ctx, px, py, px + CELL - 1, py + CELL - 1, lighten(col, 0.45));
    const [dx, dy] = DIRS[h.d];   // Augen in Fahrtrichtung
    const eyes = dx ? [[dx > 0 ? 4 : 1, 1], [dx > 0 ? 4 : 1, 4]] : [[1, dy > 0 ? 4 : 1], [4, dy > 0 ? 4 : 1]];
    for (const [ex, ey] of eyes) rect(ctx, px + ex, py + ey, px + ex, py + ey, INK);
    const lx = Math.min(Math.max(px + 3, 8), W - 8), ly = py > GY0 + 16 ? py - 10 : py + 10;
    text(ctx, lx, ly, i === seat ? "YOU" : String(i + 1), i === seat ? GOLD : col, { center: true, shadow: INK });
  });
  for (const e of fx.booms) {
    const k = st.f - e.f;
    if (k < 0 || k > 20) continue;
    const cx = GX0 + e.x * CELL + 3, cy = GY0 + e.y * CELL + 3, r = 2 + k * 1.3, col = cols[e.i];
    for (let a = 0; a < 8; a++) {
      const ang = a * Math.PI / 4 + e.i;
      const x = Math.round(cx + Math.cos(ang) * r * 1.4), y = Math.round(cy + Math.sin(ang) * r * 1.4);
      rect(ctx, x - 1, y - 1, x, y, k < 4 ? WHITE : col);
    }
  }

  // eigener Hinweis
  if (me && !me.alive) {
    rect(ctx, GX0 + 30, GY0 + 100, x1 - 30, GY0 + 140, INK);
    text(ctx, W / 2, GY0 + 106, "CRASHED", "#ff6a6a", { scale: 2, center: true });
    text(ctx, W / 2, GY0 + 125, fx.crashBy ? `CUT OFF BY ${fx.crashBy.slice(0, 8)}` : "HIT A WALL", GREY, { center: true });
  } else if (me && st.f < 75) {
    text(ctx, W / 2, y1 - 14, "STEER WITH THE STICK", WHITE, { center: true, shadow: INK });
  }
  const sec = Math.max(0, MAX_SECONDS - Math.floor(st.f / FPS));
  topBar(ctx, "LIGHT SNAKES", `SPEED ${Math.floor(speedAt(st.f / FPS) * 10) / 10}`.replace(/\.\d$/, "") + `  ${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`);
  strip(ctx, slots, seat, st.h.map((h) => (h.boost && h.alive ? "BOOST" : h.alive ? "ALIVE" : "OUT")));
}
