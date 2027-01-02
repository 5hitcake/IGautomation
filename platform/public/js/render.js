// Pixelgenaues Zeichnen auf einem 180x320-Canvas (wie die Reels, nur live im Browser)
import { GLYPHS } from "./font.js";
import { W, H, CX, CY, PR, R0, FIELD_Y0, FIELD_H, STRIP_Y, DASH_CD, FPS } from "./sumo.js";
import { COLORS, HAT_LIST, HAT_COLORS, unpackLook } from "./looks.js";

GLYPHS["~"] = [14, 21, 31, 17, 31, 10, 0];   // kleiner Roboterkopf = Bot
export const INK = "#180f22", WHITE = "#ffffff", GOLD = "#ffd640", GREY = "#78748c", BG = "#16122c";

export function hex(c) { return typeof c === "string" ? c : COLORS[c] || COLORS[0]; }
function rgb(h) { const n = parseInt(h.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; }
function css([r, g, b]) { return `rgb(${r | 0},${g | 0},${b | 0})`; }
export function lighten(h, k = 0.4) { return css(rgb(h).map((v) => v + (255 - v) * k)); }
export function darken(h, k = 0.5) { return css(rgb(h).map((v) => v * (1 - k))); }

export function rect(ctx, x0, y0, x1, y1, color) {
  ctx.fillStyle = color;
  ctx.fillRect(Math.round(x0), Math.round(y0), Math.round(x1) - Math.round(x0) + 1, Math.round(y1) - Math.round(y0) + 1);
}

function span(cx, rx, dy) { const hw = rx * Math.sqrt(Math.max(0, 1 - dy * dy)); return [Math.round(cx - hw), Math.round(cx + hw)]; }

// Gefuellte Ellipse in der Box [x0,y0,x1,y1] (wie PIL)
export function ellipse(ctx, x0, y0, x1, y1, color) {
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, rx = (x1 - x0) / 2 + 0.5, ry = (y1 - y0) / 2 + 0.5;
  ctx.fillStyle = color;
  for (let y = Math.floor(y0); y <= Math.ceil(y1); y++) {
    const dy = (y + 0.5 - cy) / ry;
    if (Math.abs(dy) > 1) continue;
    const [a, b] = span(cx, rx, dy);
    if (b > a) ctx.fillRect(a, y, b - a, 1);
  }
}

// Ellipsen-Rand, 1 Pixel breit
export function ring(ctx, x0, y0, x1, y1, color) {
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, rx = (x1 - x0) / 2 + 0.5, ry = (y1 - y0) / 2 + 0.5;
  ctx.fillStyle = color;
  for (let y = Math.floor(y0); y <= Math.ceil(y1); y++) {
    const dy = (y + 0.5 - cy) / ry;
    if (Math.abs(dy) > 1) continue;
    const [a, b] = span(cx, rx, dy);
    const idy = (y + 0.5 - cy) / (ry - 1);
    if (Math.abs(idy) >= 1 || rx <= 1.5) { ctx.fillRect(a, y, b - a, 1); continue; }
    const [ia, ib] = span(cx, rx - 1, idy);
    ctx.fillRect(a, y, Math.max(1, ia - a), 1);
    ctx.fillRect(ib, y, Math.max(1, b - ib), 1);
  }
}

export function frame(ctx, x0, y0, x1, y1, color) {
  rect(ctx, x0, y0, x1, y0, color); rect(ctx, x0, y1, x1, y1, color);
  rect(ctx, x0, y0, x0, y1, color); rect(ctx, x1, y0, x1, y1, color);
}

export function textWidth(t, s = 1) { return t ? (t.length * 6 - 1) * s : 0; }

export function text(ctx, x, y, str, color, { scale = 1, shadow = null, center = false } = {}) {
  str = String(str).toUpperCase();
  if (center) x -= Math.floor(textWidth(str, scale) / 2);
  x = Math.round(x); y = Math.round(y);
  const layers = shadow ? [[shadow, Math.max(1, Math.ceil(scale / 2))], [color, 0]] : [[color, 0]];
  for (const [col, off] of layers) {
    ctx.fillStyle = col;
    let cx = x;
    for (const ch of str) {
      const rows = GLYPHS[ch] || GLYPHS["?"];
      rows.forEach((bits, ry) => {
        for (let rx = 0; rx < 5; rx++) if (bits & (16 >> rx)) ctx.fillRect(cx + rx * scale + off, y + ry * scale + off, scale, scale);
      });
      cx += 6 * scale;
    }
  }
  return x;
}

// Zwei Augen im Stil eye an den Punkten pts (Blick nach links: fx < 0). Ohne Mund und Nase.
export function eyes(ctx, eye, pts, fx = 0, col = "#888888") {
  pts = pts.map(([x, y]) => [Math.round(x), Math.round(y)]);
  const back = fx < 0 ? 1 : 0;
  if (eye === 6) {   // Zyklop: ein grosses Auge in der Mitte
    const x = Math.round((pts[0][0] + pts[1][0]) / 2), y = Math.round((pts[0][1] + pts[1][1]) / 2);
    rect(ctx, x - 2, y - 2, x + 1, y + 1, WHITE);
    rect(ctx, x - 1 + Math.sign(fx), y - 1, x + Math.sign(fx), y, INK);
    return;
  }
  if (eye === 7) {   // Roboter-Visier: Band ueber beide Augen mit Leuchtpunkt
    const [[x0, y0], [x1, y1]] = [...pts].sort((a, b) => a[0] - b[0]);
    const y = Math.min(y0, y1);
    rect(ctx, x0 - 2, y - 1, x1 + 1, y + 1, INK);
    const gx = Math.round((x0 + x1) / 2) + Math.sign(fx) * 2;
    rect(ctx, gx - 1, y, gx, y, "#5cf0ff");
    return;
  }
  pts.forEach(([ex, ey], k) => {
    const s = k ? 1 : -1;
    if (eye === 1) {            // grosse Kulleraugen
      rect(ctx, ex - 1, ey - 2, ex + 1, ey + 1, WHITE);
      rect(ctx, ex - back, ey - 1, ex - back, ey, INK);
    } else if (eye === 2) {     // grimmig: Braue schraeg nach innen
      rect(ctx, ex - 1, ey - 1, ex, ey + 1, WHITE);
      rect(ctx, ex - back, ey, ex - back, ey, INK);
      rect(ctx, ex - 1, ey - 2, ex + 1, ey - 2, INK);
      rect(ctx, s < 0 ? ex + 1 : ex - 1, ey - 1, s < 0 ? ex + 1 : ex - 1, ey - 1, INK);
    } else if (eye === 3) {     // Sonnenbrille
      rect(ctx, ex - 2, ey - 1, ex + 1, ey + 1, INK);
      rect(ctx, ex - 1, ey - 1, ex - 1, ey - 1, "#8a84a8");
    } else if (eye === 4) {     // verschlafen: Lid halb zu
      rect(ctx, ex - 1, ey - 1, ex, ey - 1, darken(col, 0.45));
      rect(ctx, ex - 1, ey, ex, ey + 1, WHITE);
      rect(ctx, ex - back, ey + 1, ex - back, ey + 1, INK);
    } else if (eye === 5) {     // froehlich ^^
      rect(ctx, ex - 1, ey, ex - 1, ey + 1, INK);
      rect(ctx, ex, ey - 1, ex, ey - 1, INK);
      rect(ctx, ex + 1, ey, ex + 1, ey + 1, INK);
    } else if (eye === 8) {     // Knopfaugen
      rect(ctx, ex - back, ey - 1, ex - back + 1, ey + 1, INK);
      rect(ctx, ex - back, ey - 1, ex - back, ey - 1, "#ffffff");
    } else {                    // klassisch
      rect(ctx, ex - 1, ey - 1, ex, ey + 1, WHITE);
      rect(ctx, ex - back, ey, ex - back, ey, INK);
    }
  });
  if (eye === 3) {
    const [[x0, y0], [x1, y1]] = [...pts].sort((a, b) => a[0] - b[0]);
    rect(ctx, x0, Math.min(y0, y1) - 1, x1, Math.min(y0, y1) - 1, INK);
  }
}

// Hut/Frisur als Pixelbild; top = oberste Zeile des Pucks (Umriss), k = Vergroesserung
export function hat(ctx, hatIdx, x, top, col, k = 1, tint = 0) {
  const h = HAT_LIST[hatIdx];
  if (!h || !h.map.length) return;
  const pal = { K: INK, C: col, L: lighten(col, 0.45), D: darken(col, 0.5), G: GOLD, g: "#b08a20", W: WHITE,
    P: "#ff69b4", p: "#ffc0de", R: "#e82c2c", B: "#2a2438", V: "#7a3fc0", v: "#b48cff", Y: "#ffe070" };
  const tc = HAT_COLORS[tint];
  if (tc && h.main) {   // eigene Hut-/Haarfarbe: Hauptfarbe und ihre Schattierungen ersetzen
    pal[h.main] = tc;
    if (h.main === "C") { pal.L = lighten(tc, 0.45); pal.D = darken(tc, 0.45); }
    if (h.main === "V") pal.v = lighten(tc, 0.45);
    if (h.main === "G") pal.g = darken(tc, 0.35);
  }
  const rows = h.map, n = rows.length, base = top + (h.drop ?? 2) * k;
  rows.forEach((row, j) => {
    const x0 = Math.round(x + (h.dx || 0) * k - (row.length * k) / 2), y = base - (n - 1 - j) * k - k;
    for (let i = 0; i < row.length; i++) {
      const c = pal[row[i]];
      if (c) rect(ctx, x0 + i * k, y, x0 + i * k + k - 1, y + k - 1, c);
    }
  });
}

// Wie weit ein Hut ueber den Puck hinausragt (fuer Namen/Markierungen darueber)
export function hatLift(face) {
  const h = HAT_LIST[unpackLook(face)[1]];
  return h && h.map.length ? Math.max(0, h.map.length - (h.drop ?? 2) - 1) : 0;
}

// Ein Spieler-Puck mit Augen-Stil und Hut (face = packLook(eye, hat))
export function puck(ctx, x, y, color, face, dir = [0, 1], { gold = false, r = PR } = {}) {
  const col = gold ? GOLD : hex(color);
  const [eye, hatIdx, tint] = unpackLook(face);
  ellipse(ctx, x - r - 1, y - r - 1, x + r + 1, y + r + 1, INK);
  ellipse(ctx, x - r, y - r, x + r, y + r, darken(col, 0.3));
  ellipse(ctx, x - r + 1, y - r, x + r - 1, y + r - 3, col);
  ellipse(ctx, x - r / 2, y - r * 0.75, x - r / 8, y - r / 2, lighten(col, 0.6));
  const [fx, fy] = dir;
  const k = r >= 12 ? 2 : 1;
  const pts = [-1, 1].map((s) => [x + (fx * 3 + -fy * s * 3) * k, y + (-2 + fy * 2 + fx * s) * k]);
  if (k === 1) eyes(ctx, eye, pts, fx, col);
  else { ctx.save(); ctx.translate(x, y); ctx.scale(2, 2); eyes(ctx, eye, pts.map(([a, b]) => [(a - x) / 2, (b - y) / 2]), fx, col); ctx.restore(); }
  hat(ctx, hatIdx, x, Math.round(y - r - 1), hex(color), k, tint);
}

export function stars(ctx, t, n = 40) {
  for (let k = 0; k < n; k++) {
    const x = (k * 53 + 17) % W, y = (k * 97 + 31) % H;
    const tw = Math.sin(t * 2 + k) > 0.6;
    rect(ctx, x, y, x, y, tw ? WHITE : "#3a3060");
  }
}

function water(ctx, t) {
  rect(ctx, 0, FIELD_Y0, W - 1, FIELD_Y0 + FIELD_H, "#12285c");
  for (let k = 0; k < 26; k++) {
    const wy = FIELD_Y0 + ((k * 23 + Math.floor(t * 6)) % FIELD_H);
    const wx = (k * 47 + Math.floor(Math.sin(t + k) * 6) + 180) % 180;
    rect(ctx, wx, wy, wx + 6, wy, "#285096");
    rect(ctx, wx + 2, wy - 1, wx + 4, wy - 1, "#4678be");
  }
}

function floe(ctx, r) {
  ellipse(ctx, CX - r - 3, CY - r + 1, CX + r + 3, CY + r + 6, "#0a1a3c");
  ellipse(ctx, CX - r, CY - r + 3, CX + r, CY + r + 3, "#78aad2");
  ellipse(ctx, CX - r, CY - r, CX + r, CY + r, "#c4e6f8");
  ring(ctx, CX - r + 6, CY - r + 6, CX + r - 6, CY + r - 6, "#d6f0ff");
  ring(ctx, CX - 10, CY - 10, CX + 10, CY + 10, "#a0cdeb");
  ctx.strokeStyle = "#aad2eb";
  ctx.lineWidth = 1;
  for (let k = 0; k < 6; k++) {
    const a = k * 1.05 + 0.3;
    const x0 = CX + Math.cos(a) * r * 0.35, y0 = CY + Math.sin(a) * r * 0.35;
    const x1 = CX + Math.cos(a + 0.12) * r * 0.75, y1 = CY + Math.sin(a + 0.12) * r * 0.75;
    const n = Math.ceil(Math.hypot(x1 - x0, y1 - y0));
    for (let i = 0; i <= n; i++) rect(ctx, x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, "#aad2eb");
  }
  ellipse(ctx, CX - r * 0.6, CY - r * 0.75, CX - r * 0.2, CY - r * 0.55, "#e6f6ff");
}

function star(ctx, sx, sy, f) {
  const rr = 5 + (Math.floor(f / 5) % 2);
  ctx.beginPath();
  for (let k = 0; k < 10; k++) {
    const a = -Math.PI / 2 + k * Math.PI / 5, rad = k % 2 === 0 ? rr : rr / 2.3;
    ctx.lineTo(Math.round(sx + Math.cos(a) * rad), Math.round(sy + Math.sin(a) * rad));
  }
  ctx.closePath();
  ctx.fillStyle = GOLD; ctx.fill();
  ctx.strokeStyle = INK; ctx.stroke();
}

export function topBar(ctx, title, right) {
  rect(ctx, 0, 0, W - 1, 15, INK);
  rect(ctx, 0, 15, W - 1, 15, "#3a3060");
  text(ctx, 4, 4, title, GOLD);
  if (right) text(ctx, W - 4 - textWidth(right), 4, right, WHITE);
}

// Spielerleiste unten: 2x2 Kaesten mit Name und Status
export function strip(ctx, slots, seat, status) {
  rect(ctx, 0, STRIP_Y, W - 1, H - 1, INK);
  rect(ctx, 0, STRIP_Y, W - 1, STRIP_Y, "#3a3060");
  slots.forEach((s, i) => {
    if (!s) return;
    const x = (i % 2) * 90 + 2, y = STRIP_Y + 3 + Math.floor(i / 2) * 23;
    const me = i === seat;
    rect(ctx, x, y, x + 85, y + 20, me ? "#2e2652" : "#211a3c");
    if (me) frame(ctx, x, y, x + 85, y + 20, GOLD);
    const st = status[i];
    const out = st === "OUT";
    puck(ctx, x + 9, y + 10, out ? "#5a5670" : s.color, s.face, [0, 1], { r: 6 });
    let name = s.name.slice(0, 10);
    text(ctx, x + 19, y + 3, name, out ? GREY : WHITE);
    let sub = (s.bot ? "~ " : "") + (me ? "YOU" : "");
    text(ctx, x + 19, y + 12, sub.trim(), s.bot ? GREY : GOLD);
    if (st) text(ctx, x + 84 - textWidth(st), y + 12, st, st === "DASH" ? "#7cf29a" : out ? "#ff6a6a" : GREY);
  });
}

// Live-Spielbild aus einem (interpolierten) Zustand
export function drawGame(ctx, st, slots, seat, t, fx, aim = null) {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  water(ctx, t);
  floe(ctx, st.r);
  for (const sp of fx.splashes) {
    const k = st.f - sp.f;
    if (k < 0 || k > 26) continue;
    for (let rg = 0; rg < 2; rg++) {
      const rr = k * 0.9 + rg * 5;
      if (rr < 22) ring(ctx, sp.x - rr, sp.y - rr * 0.5 + 4, sp.x + rr, sp.y + rr * 0.5 + 4, "#96c8ff");
    }
  }
  if (st.s) star(ctx, st.s[0], st.s[1], st.f);
  const order = [0, 1, 2, 3].sort((a, b) => (a === seat) - (b === seat) || st.p[a].y - st.p[b].y);   // eigener Puck zuletzt (oben)
  for (const i of order) {
    const p = st.p[i], s = slots[i];
    if (!p.alive) {
      if (p.fall < 0) continue;
      const k = st.f - p.fall;
      if (k < 26) {
        const sz = Math.max(1, Math.round(PR * (1 - k / 26)));
        ellipse(ctx, p.x - sz, p.y - sz + k / 4, p.x + sz, p.y + sz + k / 4, darken(hex(s.color), 0.3));
      }
      continue;
    }
    if (p.dashing) {
      for (let k = 1; k < 4; k++) {
        const tx = p.x - p.dx * k * 5, ty = p.y - p.dy * k * 5;
        ellipse(ctx, tx - PR + k, ty - PR + k, tx + PR - k, ty + PR - k, lighten(hex(s.color), 0.3 + k * 0.15));
      }
    }
    ellipse(ctx, p.x - PR, p.y - PR + 3, p.x + PR, p.y + PR + 3, "#5a82aa");
    puck(ctx, p.x, p.y, s.color, s.face, [p.dx, p.dy], { gold: p.heavy && Math.floor(st.f / 3) % 2 });
    if (i === seat && aim && Math.hypot(aim.x, aim.y) > 0.1) {
      // Zielrichtung sofort anzeigen (reagiert ohne Netz-Verzoegerung)
      for (let k = 0; k < 3; k++) {
        const d = PR + 4 + k * 4;
        const ax = p.x + aim.x * d, ay = p.y + aim.y * d;
        rect(ctx, ax - (k < 2 ? 1 : 0), ay - (k < 2 ? 1 : 0), ax, ay, k === 2 ? WHITE : GOLD);
      }
    }
    if (i === seat) {
      const by = p.y - PR - 12 - hatLift(s.face) + (Math.floor(t * 4) % 2);
      text(ctx, p.x, by, "YOU", GOLD, { center: true, shadow: INK });
      rect(ctx, p.x - 1, by + 8, p.x + 1, by + 8, GOLD);
      rect(ctx, p.x, by + 9, p.x, by + 9, GOLD);
      // Dash-Ladebalken unter dem eigenen Puck
      const k = 1 - p.cd / DASH_CD;
      rect(ctx, p.x - 8, p.y + PR + 5, p.x + 8, p.y + PR + 6, INK);
      rect(ctx, p.x - 8, p.y + PR + 5, p.x - 8 + Math.round(16 * k), p.y + PR + 6, k >= 1 ? "#7cf29a" : GREY);
    } else {
      text(ctx, p.x, p.y - PR - 10 - hatLift(s.face), s.name.slice(0, 6), hex(s.color), { center: true, shadow: INK });
    }
  }
  topBar(ctx, "SUMO ICE", `ICE ${Math.round(st.r / R0 * 100)}%`);
  strip(ctx, slots, seat, st.p.map((p) => (!p.alive ? "OUT" : p.cd === 0 ? "DASH" : "...")));
}

export function drawLobby(ctx, slots, seat, left, t, title = "SUMO ICE", rule = "PUSH THEM INTO THE WATER", warm = null, party = "") {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  stars(ctx, t);
  topBar(ctx, title, party ? `PARTY ${party}` : "LOBBY");
  text(ctx, W / 2, 34, party ? "WAITING FOR FRIENDS" : "FINDING RIVALS", WHITE, { center: true, shadow: INK });
  const dots = ".".repeat(1 + (Math.floor(t * 2) % 3));
  text(ctx, W / 2, 46, dots, GREY, { center: true });
  text(ctx, W / 2, 62, String(left), GOLD, { scale: 4, center: true, shadow: INK });
  for (let i = 0; i < 4; i++) {
    const s = slots[i], y = 110 + i * 34;
    rect(ctx, 14, y, 165, y + 28, i === seat ? "#2e2652" : "#211a3c");
    if (i === seat) frame(ctx, 14, y, 165, y + 28, GOLD);
    if (s) {
      const mine = i === seat && warm;
      const sh = mine ? Math.round(Math.sin(t * 60) * Math.min(2, warm.heat * 2)) : 0;
      puck(ctx, 30 + sh, y + 14, s.color, s.face, mine && warm.dir ? warm.dir : [0, 1]);
      text(ctx, 46, y + 7, s.name, WHITE);
      const w = mine ? warm.score : s.w || 0;
      if (w > 0) text(ctx, 160 - textWidth(String(w)), y + 7, String(w), mine ? GOLD : "#ffb070");
      text(ctx, 46, y + 17, i === seat ? "YOU" : s.bot ? "~ BOT" : "READY", i === seat ? GOLD : GREY);
    } else {
      ring(ctx, 22, y + 6, 38, y + 22, "#3a3060");
      text(ctx, 46, y + 11, "WAITING" + dots, "#5a5480");
    }
  }
  if (warm) {   // Lobby-Minispiel
    const k = Math.min(1, warm.heat);
    rect(ctx, 14, 250, 165, 257, INK);
    rect(ctx, 15, 251, 15 + Math.round(149 * k), 256, k > 0.8 ? "#ff6a3a" : k > 0.4 ? GOLD : "#7cf29a");
    text(ctx, W / 2, 262, warm.score ? `WARM-UP ${warm.score}  BEST ${warm.best}` : "SPIN THE STICK + TAP THE", warm.score ? WHITE : GREY, { center: true });
    text(ctx, W / 2, 274, warm.score ? (warm.heat > 0.8 ? "ON FIRE!" : "KEEP SPINNING!") : "BUTTON TO WARM UP!", warm.heat > 0.8 ? "#ff6a3a" : GREY, { center: true });
  } else {
    text(ctx, W / 2, 262, "EMPTY SEATS GET BOTS", GREY, { center: true });
    text(ctx, W / 2, 274, `WHEN THE TIMER HITS 0`, GREY, { center: true });
  }
  text(ctx, W / 2, 296, rule, "#96c8ff", { center: true });
}

export function countdown(ctx, n) {
  const label = n > 0 ? String(n) : "GO!";
  text(ctx, W / 2, 110, label, n > 0 ? WHITE : GOLD, { scale: n > 0 ? 6 : 4, center: true, shadow: INK });
}

export function drawResult(ctx, res, slots, seat, t, title = "SUMO ICE") {
  rect(ctx, 0, 0, W - 1, H - 1, BG);
  stars(ctx, t);
  topBar(ctx, title, "RESULT");
  const win = res.ranking[0];
  const youWon = win === seat;
  text(ctx, W / 2, 28, youWon ? "YOU WIN!" : "WINNER", GOLD, { scale: 2, center: true, shadow: INK });
  const bounce = Math.abs(Math.sin(t * 4)) * 4;
  puck(ctx, W / 2, 68 - bounce, slots[win].color, slots[win].face, [0, 1], { r: 14 });
  text(ctx, W / 2, 88, slots[win].name, WHITE, { center: true, shadow: INK });
  const medals = [GOLD, "#d0d0e0", "#d08850", GREY];
  res.ranking.forEach((i, place) => {
    const s = slots[i], y = 106 + place * 30;
    rect(ctx, 12, y, 167, y + 25, i === seat ? "#2e2652" : "#211a3c");
    if (i === seat) frame(ctx, 12, y, 167, y + 25, GOLD);
    text(ctx, 20, y + 7, String(place + 1), medals[place], { scale: 2 });
    puck(ctx, 44, y + 12, s.color, s.face, [0, 1], { r: 7 });
    text(ctx, 56, y + 5, s.name, WHITE);
    text(ctx, 56, y + 15, (s.bot ? "~ BOT  " : "") + (res.stats ? res.stats[i] : `${res.hits[i]} HITS`), GREY);
    if (!s.bot) text(ctx, 162 - textWidth(`+${res.points[i]}`), y + 9, `+${res.points[i]}`, res.points[i] ? "#7cf29a" : GREY);
  });
  if (res.mult > 1) text(ctx, W / 2, 230, "X2 POINTS: REAL RIVALS!", GOLD, { center: true });
}

export { FPS };
