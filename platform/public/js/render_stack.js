// BLOCK STACK zeichnen: grosser eigener Schacht, rechts NEXT, eigene Reihen und die drei Gegner klein
import { COLS, ROWS, HIDDEN, CELLS, GARBAGE, MAX_SECONDS, landY, heights } from "./blockstack.js";
import { W, H } from "./sumo.js";
import { rect, frame, text, textWidth, topBar, strip, lighten, darken, hex, BG, INK, GOLD, GREY, WHITE } from "./render.js";

export const TYPE_COLORS = ["#4fd6ff", "#ffd640", "#b06cff", "#6cf28a", "#ff5a6a", "#ff9a3c", "#4f7cff"];
const GARBAGE_COLOR = "#6e6a82";
const VIS = ROWS - HIDDEN;
const C = 10, X0 = 8, Y0 = 24;                 // eigener Schacht: 100 x 200
const MC = 2, MX = 118;                        // Gegner: 20 x 40

function cellColor(v, dead) {
  if (dead) return "#4a4660";
  return v === GARBAGE ? GARBAGE_COLOR : TYPE_COLORS[v - 1];
}

function cell(ctx, x, y, col, size = C) {
  rect(ctx, x, y, x + size - 1, y + size - 1, col);
  if (size < 4) return;
  rect(ctx, x, y, x + size - 2, y, lighten(col, 0.45));
  rect(ctx, x, y, x, y + size - 2, lighten(col, 0.25));
  rect(ctx, x, y + size - 1, x + size - 1, y + size - 1, darken(col, 0.45));
  rect(ctx, x + size - 1, y, x + size - 1, y + size - 1, darken(col, 0.45));
}

function pieceCells(pc) { return CELLS[pc.type][pc.rot & 3].map(([cx, cy]) => [pc.x + cx, pc.y + cy]); }

function well(ctx, board, x0, y0, size, dead) {
  for (let y = HIDDEN; y < ROWS; y++) {
    for (let x = 0; x < COLS; x++) {
      const v = board[y * COLS + x];
      if (v) cell(ctx, x0 + x * size, y0 + (y - HIDDEN) * size, cellColor(v, dead), size);
    }
  }
}

function miniPiece(ctx, type, cx, cy, size) {
  if (type < 0) return;
  const cells = CELLS[type][0];
  const xs = cells.map((c) => c[0]), ys = cells.map((c) => c[1]);
  const w = (Math.max(...xs) - Math.min(...xs) + 1) * size, h = (Math.max(...ys) - Math.min(...ys) + 1) * size;
  for (const [x, y] of cells) {
    cell(ctx, cx - w / 2 + (x - Math.min(...xs)) * size, cy - h / 2 + (y - Math.min(...ys)) * size, TYPE_COLORS[type], size);
  }
}

export function drawStack(ctx, st, slots, seat, t, fx, mine) {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  const me = st.p[seat] || st.p[0];
  const myBoard = st.boards[seat] || st.boards[0];
  const myColor = hex(slots[seat]?.color ?? 0);
  const danger = me.alive && Math.max(...heights(myBoard)) >= VIS - 4;
  const shake = fx.shake && st.f - fx.shake < 6 ? ((st.f % 2) * 2 - 1) : 0;
  const x0 = X0 + shake;

  // eigener Schacht
  const border = danger && Math.floor(t * 6) % 2 ? "#ff5a6a" : myColor;
  rect(ctx, x0 - 3, Y0 - 3, x0 + COLS * C + 2, Y0 + VIS * C + 2, INK);
  frame(ctx, x0 - 2, Y0 - 2, x0 + COLS * C + 1, Y0 + VIS * C + 1, border);
  frame(ctx, x0 - 1, Y0 - 1, x0 + COLS * C, Y0 + VIS * C, darken(border, 0.4));
  rect(ctx, x0, Y0, x0 + COLS * C - 1, Y0 + VIS * C - 1, "#0e0c1e");
  for (let gx = 1; gx < COLS; gx++) rect(ctx, x0 + gx * C, Y0, x0 + gx * C, Y0 + VIS * C - 1, "#16142c");
  for (let gy = 1; gy < VIS; gy++) rect(ctx, x0, Y0 + gy * C, x0 + COLS * C - 1, Y0 + gy * C, "#16142c");
  well(ctx, myBoard, x0, Y0, C, !me.alive);

  if (mine && me.alive) {
    const ghost = { ...mine, y: landY(myBoard, mine) };
    const col = TYPE_COLORS[mine.type];
    if (!mine.dropped) {
      for (const [x, y] of pieceCells(ghost)) {
        if (y < HIDDEN) continue;
        const gx = x0 + x * C, gy = Y0 + (y - HIDDEN) * C;
        frame(ctx, gx, gy, gx + C - 1, gy + C - 1, darken(col, 0.35));
      }
    }
    for (const [x, y] of pieceCells(mine)) {
      if (y < HIDDEN) continue;
      cell(ctx, x0 + x * C, Y0 + (y - HIDDEN) * C, col);
    }
  }
  // abgeraeumte Reihen blitzen auf
  for (const c of fx.clears) {
    const k = st.f - c.f;
    if (k < 0 || k > 8) continue;
    const w = Math.round((COLS * C / 2) * (1 - k / 8));
    for (const r of c.rows) {
      const yy = Y0 + (r - HIDDEN) * C;
      rect(ctx, x0 + COLS * C / 2 - w, yy, x0 + COLS * C / 2 + w - 1, yy + C - 1, WHITE);
    }
  }
  // ankommender Muell: roter Balken links
  if (me.pending > 0 && me.alive) {
    const h = Math.min(VIS, me.pending) * C;
    const col = Math.floor(t * 8) % 2 ? "#ff3c3c" : "#ff8a8a";
    rect(ctx, 2, Y0 + VIS * C - h, 4, Y0 + VIS * C - 1, col);
  }
  if (!me.alive) {
    const why = fx.outWhy?.[seat] === "trash" ? "TRASH PUSHED" : "NO ROOM AT";
    rect(ctx, x0, Y0 + 78, x0 + COLS * C - 1, Y0 + 130, INK);
    text(ctx, x0 + COLS * C / 2, Y0 + 82, "OUT", "#ff6a6a", { scale: 2, center: true });
    text(ctx, x0 + COLS * C / 2, Y0 + 98, why, GREY, { center: true });
    text(ctx, x0 + COLS * C / 2, Y0 + 107, fx.outWhy?.[seat] === "trash" ? "YOU OVER THE TOP" : "THE TOP", GREY, { center: true });
    text(ctx, x0 + COLS * C / 2, Y0 + 119, `${me.lines} LINES COUNT`, GOLD, { center: true });
  }

  // rechts: NEXT
  text(ctx, MX, Y0, "NEXT", GREY);
  rect(ctx, MX - 2, Y0 + 9, 176, Y0 + 39, "#211a3c");
  frame(ctx, MX - 2, Y0 + 9, 176, Y0 + 39, "#3a3060");
  if (me.alive) miniPiece(ctx, me.next, (MX - 2 + 176) / 2, Y0 + 24, 6);
  text(ctx, MX, Y0 + 45, "LINES", GREY);
  text(ctx, MX, Y0 + 54, String(me.lines), WHITE, { scale: 2 });

  // drei Gegner klein
  let k = 0;
  for (let i = 0; i < 4; i++) {
    if (i === seat) continue;
    const s = slots[i], p = st.p[i];
    const y = 100 + k * 50;
    k++;
    if (!s) continue;
    const col = hex(s.color);
    text(ctx, MX - 2, y, s.name.slice(0, 9), p.alive ? col : GREY);
    const by = y + 9;
    rect(ctx, MX - 1, by - 1, MX + COLS * MC, by + VIS * MC, p.alive ? darken(col, 0.3) : "#3a3060");
    rect(ctx, MX, by, MX + COLS * MC - 1, by + VIS * MC - 1, "#0e0c1e");
    well(ctx, st.boards[i], MX, by, MC, !p.alive);
    if (p.alive && p.type >= 0) {
      for (const [x, yy] of pieceCells(p)) if (yy >= HIDDEN) rect(ctx, MX + x * MC, by + (yy - HIDDEN) * MC, MX + x * MC + MC - 1, by + (yy - HIDDEN) * MC + MC - 1, TYPE_COLORS[p.type]);
    }
    const tx = MX + COLS * MC + 5;
    if (p.alive) {
      text(ctx, tx, by + 4, String(p.lines), WHITE);
      text(ctx, tx, by + 13, "LN", GREY);
      if (p.pending > 0) rect(ctx, MX - 3, by + VIS * MC - Math.min(VIS, p.pending) * MC, MX - 2, by + VIS * MC - 1, "#ff3c3c");
    } else { text(ctx, tx, by + 4, String(p.lines), GREY); text(ctx, tx, by + 13, "OUT", "#ff6a6a"); }
  }

  // Angriffe als kurze Einblendung
  for (const pop of fx.pops) {
    const age = st.f - pop.f;
    if (age < 0 || age > 40) continue;
    const from = slots[pop.from], to = slots[pop.to];
    if (!from || !to) continue;
    const msg = pop.to === seat ? `${from.name.slice(0, 7)} +${pop.n}!` : pop.from === seat ? `+${pop.n} TO ${to.name.slice(0, 6)}` : null;
    if (!msg) continue;
    const y = Y0 + 70 - Math.min(14, age / 2);
    text(ctx, x0 + COLS * C / 2, y, msg, pop.to === seat ? "#ff6a6a" : "#7cf29a", { center: true, shadow: INK });
  }

  // unter dem Schacht
  const by = Y0 + VIS * C + 6;
  const others = st.p.filter((p, i) => i !== seat);
  const target = Math.max(0, ...others.map((p) => p.lines));
  if (me.alive && others.every((p) => !p.alive)) {   // als Letzter uebrig: Ziel anzeigen
    text(ctx, x0 + COLS * C / 2, by, "LAST ONE LEFT!", GOLD, { center: true });
    text(ctx, x0 + COLS * C / 2, by + 10, me.lines > target ? "YOU LEAD! GO ON" : `BEAT ${target} LINES`, me.lines > target ? "#7cf29a" : WHITE, { center: true });
  } else if (me.alive && me.pending > 0) text(ctx, x0 + COLS * C / 2, by, `TRASH INCOMING ${me.pending}`, "#ff6a6a", { center: true });
  else if (me.alive) text(ctx, x0 + COLS * C / 2, by, "MOST LINES WINS!", GREY, { center: true });
  if (st.f < 90) text(ctx, x0 + COLS * C / 2, by + 10, "YOU", GOLD, { center: true });

  const sec = Math.max(0, MAX_SECONDS - Math.floor(st.f / 30));   // Restzeit
  topBar(ctx, "BLOCK STACK", `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`);
  strip(ctx, slots, seat, st.p.map((p) => (p.alive ? `${p.lines} LN` : `OUT ${p.lines}`)));
  void textWidth;
}
