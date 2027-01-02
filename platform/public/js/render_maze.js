// COIN MAZE zeichnen: Labyrinth, Muenzen, Kristalle, Schleim-Monster, Spieler mit Augen in Laufrichtung
import { MC, MR, CELL, MX0, MY0, DIRS, MAX_SECONDS, FPS } from "./coinmaze.js";
import { W, H } from "./sumo.js";
import { rect, text, topBar, strip, lighten, darken, hex, eyes, hat, hatLift, BG, INK, GOLD, WHITE } from "./render.js";
import { unpackLook } from "./looks.js";

const WC = "#342870", WE = "#7864e6", WD = darken("#7864e6", 0.3), SLIME = "#5adc6e";

function disc(ctx, cx, cy, r, col) {
  for (let y = -r; y <= r; y++) { const w = Math.floor(Math.sqrt(r * r - y * y + r * 0.8)); rect(ctx, cx - w, cy + y, cx + w, cy + y, col); }
}

export function drawMaze(ctx, st, slots, seat, t, fx) {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  const wall = st.wall;
  if (wall) {
    for (let y = 0; y < MR; y++) for (let x = 0; x < MC; x++) {
      if (!wall[y * MC + x]) continue;
      const px = MX0 + x * CELL, py = MY0 + y * CELL, w = (xx, yy) => xx < 0 || xx >= MC || yy < 0 || yy >= MR || wall[yy * MC + xx];
      rect(ctx, px, py, px + CELL - 1, py + CELL - 1, WC);
      if (!w(x, y - 1)) rect(ctx, px, py, px + CELL - 1, py, WE);
      if (!w(x, y + 1)) rect(ctx, px, py + CELL - 1, px + CELL - 1, py + CELL - 1, WD);
      if (!w(x - 1, y)) rect(ctx, px, py, px, py + CELL - 1, WE);
      if (!w(x + 1, y)) rect(ctx, px + CELL - 1, py, px + CELL - 1, py + CELL - 1, WD);
    }
  }
  if (st.coins) for (let k = 0; k < st.coins.length; k++) {
    const v = st.coins[k];
    if (!v) continue;
    const cx = MX0 + (k % MC) * CELL + 5, cy = MY0 + Math.floor(k / MC) * CELL + 5;
    if (v === 1) rect(ctx, cx - 1, cy - 1, cx, cy, GOLD);
    else { disc(ctx, cx, cy, 3, darken(GOLD, 0.4)); disc(ctx, cx, cy, 2, GOLD); rect(ctx, cx - 1, cy - 1, cx - 1, cy - 1, WHITE); }
  }
  for (const [x, y] of st.g) {
    const cx = MX0 + x * CELL + 5, cy = MY0 + y * CELL + 5, r = Math.floor(t * 6) % 2 ? 4 : 3;
    for (let k = -r; k <= r; k++) { const w = r - Math.abs(k); rect(ctx, cx - w, cy + k, cx + w, cy + k, Math.abs(k) === r || w === 0 ? WHITE : "#78f0ff"); }
  }
  for (const m of st.m) {
    if (m.home) continue;
    const cx = Math.round(MX0 + m.x * CELL + 5), cy = Math.round(MY0 + m.y * CELL + 5);
    const wob = Math.round(Math.sin(t * 15 + m.x));
    const col = m.scared ? (m.scared > 45 || Math.floor(t * 8) % 2 ? "#c8c8ff" : WHITE) : SLIME;
    rect(ctx, cx - 5, cy - 4 + wob, cx + 5, cy + 5, INK);
    rect(ctx, cx - 4, cy - 3 + wob, cx + 4, cy + 4, col);
    rect(ctx, cx - 3, cy - 4 + wob, cx + 3, cy - 4 + wob, col);
    for (let k = -4; k <= 4; k += 3) rect(ctx, cx + k, cy + 5, cx + k, cy + 5, col);
    if (m.scared) { rect(ctx, cx - 2, cy - 1, cx - 2, cy - 1, INK); rect(ctx, cx + 2, cy - 1, cx + 2, cy - 1, INK); rect(ctx, cx - 2, cy + 2, cx + 2, cy + 2, INK); }
    else { rect(ctx, cx - 2, cy, cx - 1, cy + 1, "#ff3c3c"); rect(ctx, cx + 1, cy, cx + 2, cy + 1, "#ff3c3c"); rect(ctx, cx - 3, cy - 2, cx - 1, cy - 2, INK); rect(ctx, cx + 1, cy - 2, cx + 3, cy - 2, INK); }
  }
  st.p.forEach((p, i) => {
    if ((p.stun || p.safe) && Math.floor(t * 10) % 2) return;
    const cx = Math.round(MX0 + p.x * CELL + 5), cy = Math.round(MY0 + p.y * CELL + 5);
    let col = hex(slots[i]?.color ?? i);
    if (p.power && Math.floor(t * 15) % 2) col = WHITE;
    if (p.power) { disc(ctx, cx, cy, 7, GOLD); disc(ctx, cx, cy, 6, BG); }
    if (p.sprint) rect(ctx, cx - (p.d === 1 ? 9 : p.d === 3 ? -7 : 1), cy + (p.d === 2 ? -9 : p.d === 0 ? 7 : 0), cx - (p.d === 1 ? 8 : p.d === 3 ? -8 : -1), cy + (p.d === 2 ? -8 : p.d === 0 ? 8 : 0), lighten(col, 0.4));
    disc(ctx, cx, cy, 5, INK);
    disc(ctx, cx, cy, 4, col);
    rect(ctx, cx - 2, cy - 3, cx - 1, cy - 3, lighten(col, 0.6));
    const [ex, ey] = p.d >= 0 ? DIRS[p.d] : [0, 1];
    const [eye, hi, tint] = unpackLook(slots[i]?.face);
    eyes(ctx, eye, [-1, 1].map((s) => [cx + ex * 2 + (ey ? s * 2 : 0), cy + ey * 2 + (ex ? s * 2 : 0) - 1]), ex, col);
    hat(ctx, hi, cx, cy - 5, hex(slots[i]?.color ?? i), 1, tint);
    if (i === seat && fx.want >= 0 && fx.want !== p.d) {   // naechste Kurve: Pfeil vor der eigenen Figur
      const [ax, ay] = DIRS[fx.want], bx = cx + ax * 9, by = cy + ay * 9;
      for (let k = 0; k < 3; k++) {
        const w = 2 - k, tx = bx + ax * k, ty = by + ay * k;
        if (ax) rect(ctx, tx, ty - w, tx, ty + w, GOLD); else rect(ctx, tx - w, ty, tx + w, ty, GOLD);
      }
    }
    text(ctx, cx, cy - 13 - hatLift(slots[i]?.face), i === seat ? "YOU" : String(i + 1), i === seat ? GOLD : col, { center: true, shadow: INK });
  });
  for (const pop of fx.pops) {
    const k = st.f - pop.f;
    if (k < 0 || k > 25) continue;
    text(ctx, MX0 + pop.x * CELL + 5, MY0 + pop.y * CELL - 6 - k * 0.8, pop.txt, pop.txt.startsWith("-") ? "#ff5a5a" : GOLD, { center: true, shadow: INK });
  }
  const me = st.p[seat];
  if (me?.stun) text(ctx, W / 2, MY0 + MR * CELL + 4, "CAUGHT! BACK TO START", "#ff6a6a", { center: true });
  else if (me?.power) text(ctx, W / 2, MY0 + MR * CELL + 4, "POWER! CATCH THE SLIMES", "#78f0ff", { center: true });
  else if (st.f < 90) text(ctx, W / 2, MY0 + MR * CELL + 4, "TAP AN ARROW TO TURN", WHITE, { center: true });
  const sec = Math.max(0, MAX_SECONDS - Math.floor(st.f / FPS));
  topBar(ctx, "COIN MAZE", `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`);
  strip(ctx, slots, seat, st.p.map((p) => `${p.score} COINS`));
}
