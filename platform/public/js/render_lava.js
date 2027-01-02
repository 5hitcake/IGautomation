// LAVA CLIMB zeichnen: Kamera folgt dem eigenen Spieler, Plattformen aus dem Seed, steigende Lava
import { WALL_L, platX, FPS, MAX_SECONDS } from "./lavaclimb.js";
import { W, FIELD_Y0, FIELD_H } from "./sumo.js";
import { rect, frame, text, topBar, strip, lighten, darken, hex, eyes, hat, hatLift, INK, GOLD, WHITE } from "./render.js";
import { unpackLook } from "./looks.js";

const PLAT_COL = { ground: "#5a5064", stone: "#827896", crumble: "#96643c", spring: "#827896", move: "#508cc8" };
const Y_TOP = FIELD_Y0, Y_BOT = FIELD_Y0 + FIELD_H;

export function drawLava(ctx, st, slots, seat, t, fx, world) {
  const cam = fx.cam, sy = (y) => Y_BOT - (y - cam);
  for (let yy = Y_TOP; yy < Y_BOT; yy += 2) {
    const k = (yy - Y_TOP) / FIELD_H;
    rect(ctx, 0, yy, W - 1, yy + 1, `rgb(${30 + 40 * k | 0},${16 + 6 * k | 0},${46 - 10 * k | 0})`);
  }
  for (const x of [0, W - WALL_L]) {   // Felswaende
    for (let k = -2; k < 9; k++) {
      const wy = Math.round(sy(Math.floor(cam / 40) * 40 + k * 40));
      rect(ctx, x, wy - 40, x + WALL_L - 1, wy, "#3c2c46");
      rect(ctx, x, wy, x + WALL_L - 1, wy, "#281c32");
      rect(ctx, x + 3, wy - 20, x + 3, wy - 20, "#5a4664");
    }
  }
  for (let m = Math.floor(cam / 100) * 100; m < cam + FIELD_H + 100; m += 100) {
    const yy = Math.round(sy(m));
    if (m > 0 && yy > Y_TOP && yy < Y_BOT - 4) text(ctx, WALL_L + 2, yy - 3, `${m / 10}M`, "#786490");
  }
  const tt = st.f / FPS;
  const r0 = Math.max(0, Math.floor((cam - 10) / 30) - 1), r1 = Math.min(world.byRow.length - 1, Math.ceil((cam + FIELD_H + 10) / 30) + 1);
  for (let r = r0; r <= r1; r++) for (const k of world.byRow[r]) {
    if (fx.gone.has(k)) continue;
    const pl = world.plats[k], yy = Math.round(sy(pl.y));
    if (yy < Y_TOP - 4 || yy > Y_BOT + 6) continue;
    let [x0, x1] = platX(pl, tt);
    const shake = fx.cracking.has(k) ? (Math.floor(t * 30) % 2) * 2 - 1 : 0;
    x0 = Math.round(x0) + shake; x1 = Math.round(x1) + shake;
    const col = PLAT_COL[pl.kind];
    rect(ctx, x0, yy, x1, yy + 5, INK);
    rect(ctx, x0 + 1, yy + 1, x1 - 1, yy + 4, col);
    rect(ctx, x0 + 1, yy + 1, x1 - 1, yy + 1, lighten(col, 0.4));
    if (pl.kind === "crumble") for (let cx = x0 + 4; cx < x1 - 2; cx += 7) { rect(ctx, cx, yy + 2, cx, yy + 2, darken(col, 0.5)); rect(ctx, cx + 1, yy + 3, cx + 1, yy + 3, darken(col, 0.5)); }
    if (pl.kind === "spring") {
      const mx = (x0 + x1) >> 1;
      rect(ctx, mx - 4, yy - 4, mx + 4, yy - 3, GOLD);
      rect(ctx, mx - 3, yy - 2, mx + 3, yy - 2, "#c8a028");
      rect(ctx, mx - 3, yy - 1, mx + 3, yy - 1, "#c8a028");
    }
  }
  st.p.forEach((p, i) => {
    if (!p.alive) return;
    const col = hex(slots[i]?.color ?? i), yy = sy(p.y), x = Math.round(p.x);
    const label = i === seat ? "YOU" : String(i + 1), lc = i === seat ? GOLD : col;
    if (yy < Y_TOP + 2) {   // oberhalb des Bildes: Pfeil
      for (let k = 0; k < 4; k++) rect(ctx, x - k, Y_TOP + 3 + k, x + k, Y_TOP + 3 + k, col);
      text(ctx, x, Y_TOP + 9, label, lc, { center: true, shadow: INK });
      return;
    }
    if (yy > Y_BOT - 2) return;
    let w = 5, h = 9;
    if (p.squash) { w = 7; h = 7; } else if (p.air && p.vy > 150) { w = 4; h = 11; }
    const y1 = Math.round(yy), y0 = y1 - h;
    rect(ctx, x - w - 1, y0 - 1, x + w + 1, y1, INK);
    rect(ctx, x - w, y0, x + w, y1 - 1, col);
    rect(ctx, x - w, y0, x + w, y0, lighten(col, 0.5));
    const [eye, hi, tint] = unpackLook(slots[i]?.face);
    eyes(ctx, eye, [[x - 2, y0 + 4], [x + 2, y0 + 4]], 0, col);
    hat(ctx, hi, x, y0 - 1, col, 1, tint);
    const ht = hatLift(slots[i]?.face);
    text(ctx, Math.min(Math.max(x, 12), W - 12), y0 - 10 - ht, label, lc, { center: true, shadow: INK });
  });
  const ly = Math.round(sy(st.lava));   // Lava
  const glow = Math.max(Y_TOP, ly - 26);
  for (let yy = glow; yy < Math.min(ly, Y_BOT); yy += 2) {
    const a = (yy - glow) / 26;
    rect(ctx, 0, yy, W - 1, yy, `rgb(${60 + 120 * a | 0},${20 + 30 * a | 0},40)`);
  }
  if (ly < Y_BOT) {
    for (let x = 0; x < W; x += 2) {
      const wy = ly + Math.round(Math.sin(x * 0.15 + t * 4) * 2);
      rect(ctx, x, wy, x + 1, wy, "#ffc83c");
      rect(ctx, x, wy + 1, x + 1, Y_BOT - 1, "#f05a1e");
    }
    for (let k = 0; k < 8; k++) {
      const bx = (k * 37 + Math.floor(t * 9)) % W, by = ly + 6 + (k * 13 + Math.floor(t * 20)) % Math.max(1, Y_BOT - ly - 4);
      if (by < Y_BOT) rect(ctx, bx, by, bx + 2, by + 1, "#ffa032");
    }
  }
  for (const pop of fx.pops) {
    const k = (st.f - pop.f), yy = sy(pop.y);
    for (let a = 0; a < 6; a++) {
      const ang = a * Math.PI / 3 + 0.5;
      const px = pop.x + Math.cos(ang) * k * 1.2, py = yy - Math.abs(Math.sin(ang)) * k * 1.5 + k * k * 0.05;
      rect(ctx, px, py, px + 1, py + 1, "#ffc850");
    }
  }
  const me = st.p[seat];
  if (me && !me.alive) {
    rect(ctx, 30, 100, W - 31, 140, INK); frame(ctx, 30, 100, W - 31, 140, "#ff6a6a");
    text(ctx, W / 2, 106, "BURNED!", "#ff6a6a", { scale: 2, center: true });
    text(ctx, W / 2, 126, `YOU CLIMBED ${me.h} M`, WHITE, { center: true });
  } else if (me && st.p.filter((p) => p.alive).length === 1) {
    const sec = Math.max(0, MAX_SECONDS - Math.floor(st.f / FPS));
    text(ctx, W / 2, Y_TOP + 6, "LAST ONE LEFT!", GOLD, { center: true, shadow: INK });
    text(ctx, W / 2, Y_TOP + 16, `CLIMB HIGHER  0:${String(sec).padStart(2, "0")}`, WHITE, { center: true, shadow: INK });
  } else if (me && sy(me.y) - sy(st.lava) > -40 && Math.floor(t * 4) % 2) {
    text(ctx, W / 2, Y_TOP + 20, "JUMP! LAVA!", "#ff6a3a", { center: true, shadow: INK });
  }
  topBar(ctx, "LAVA CLIMB", `LAVA ${Math.max(0, Math.floor(st.lava / 10))}M`);
  strip(ctx, slots, seat, st.p.map((p) => (p.alive ? `${p.h}M` : "OUT")));
}
