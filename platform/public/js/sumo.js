// SUMO ICE – gemeinsame Spiellogik (Server rechnet, Browser zeichnet).
// Portiert aus scripts/party/games/sumoice.py: gleiche Physik, gleiche Bot-Ideen,
// aber Spieler steuern mit einem Richtungsvektor und einem Dash.

export const FPS = 30;
export const W = 180, H = 320;
export const TOP_H = 16, STRIP_Y = 272;
export const FIELD_Y0 = TOP_H, FIELD_H = STRIP_Y - TOP_H;
export const CX = 90, CY = FIELD_Y0 + FIELD_H / 2;
export const R0 = 84, R_MIN = 28;
export const SHRINK_START = 8, SHRINK_END = 48;
export const MAX_SECONDS = 70;
export const PR = 8;
const SUB = 4;
const DT = 1 / (FPS * SUB);
const ACC = 230;
const FRICTION = 0.9;
const DASH = 150;
const HUMAN_SPEED = 115;
export const DASH_CD = Math.round(2.4 * FPS);
const STARTS = [Math.PI / 2, -Math.PI / 2, Math.PI, 0];

export function radiusAt(t) {
  if (t < SHRINK_START) return R0;
  const k = Math.min(1, (t - SHRINK_START) / (SHRINK_END - SHRINK_START));
  return R0 - (R0 - R_MIN) * Math.pow(k, 0.85);
}

// Kleiner deterministischer Zufall (mulberry32)
export function rng(seed) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return {
    random: next,
    uniform: (lo, hi) => lo + (hi - lo) * next(),
    int: (lo, hi) => lo + Math.floor(next() * (hi - lo + 1)),
    gauss: (mu, sd) => mu + sd * Math.sqrt(-2 * Math.log(next() || 1e-9)) * Math.cos(2 * Math.PI * next()),
  };
}

function newPuck(i) {
  const a = STARTS[i];
  return {
    i, x: CX + Math.cos(a) * 50, y: CY + Math.sin(a) * 50, vx: 0, vy: 0, ax: 0, ay: 0,
    alive: true, cd: FPS, heavy: 0, think: 0, dashing: 0, lastHit: [-1, -999],
    fall: null, face: [0, 1], grudge: -1, hits: 0,
  };
}

export class SumoGame {
  // bots: Array(4) mit null (Mensch) oder {skill: 0..1}
  constructor(seed, bots) {
    this.r = rng(seed);
    this.bots = bots;
    this.pucks = [0, 1, 2, 3].map(newPuck);
    this.inputs = [0, 1, 2, 3].map(() => ({ x: 0, y: 0, dash: false }));
    this.f = 0;
    this.star = null;
    this.starTimer = 6 * FPS;
    this.outOrder = [];
    this.events = [];   // pro Tick geleert: [typ, spieler]
    this.over = false;
    this.ranking = null;
  }

  get t() { return this.f / FPS; }
  get radius() { return radiusAt(this.t); }

  // x/y: Stick (Wunsch-Richtung), dash: rammen; ax/ay: Richtung fuer den Dash, falls der Stick gerade losgelassen ist
  setInput(i, x, y, dash, ax, ay) {
    const d = Math.hypot(x, y);
    if (d > 1) { x /= d; y /= d; }
    const inp = this.inputs[i];
    inp.x = Number.isFinite(x) ? x : 0;
    inp.y = Number.isFinite(y) ? y : 0;
    if (dash) {
      inp.dash = true;
      inp.aim = Number.isFinite(ax) && Number.isFinite(ay) && Math.hypot(ax, ay) > 0.2 ? [ax, ay] : null;
    }
  }

  // Nachricht vom Browser (Server): {x, y, d, ax, ay}
  input(i, m) { this.setInput(i, Number(m.x) || 0, Number(m.y) || 0, !!m.d, Number(m.ax), Number(m.ay)); }

  stats() { return this.pucks.map((p) => `${p.hits} HITS`); }

  step() {
    if (this.over) return;
    this.events = [];
    const r = this.radius;
    const P = this.pucks;
    if (--this.starTimer <= 0 && !this.star) {
      const a = this.r.uniform(0, 2 * Math.PI), d = this.r.uniform(0, r * 0.6);
      this.star = [CX + Math.cos(a) * d, CY + Math.sin(a) * d];
    }
    for (const p of P) {
      if (!p.alive) continue;
      p.cd = Math.max(0, p.cd - 1);
      p.heavy = Math.max(0, p.heavy - 1);
      p.dashing = Math.max(0, p.dashing - 1);
      if (this.bots[p.i]) {
        if (--p.think <= 0) this.decide(p, r);
      } else {
        // Wie die Bots: der Stick gibt die Wunsch-Geschwindigkeit vor, der Puck bremst und
        // lenkt selbst dorthin (gutes Ice-Feeling, aber kein endloses Wegrutschen).
        const inp = this.inputs[p.i];
        const mag = Math.hypot(inp.x, inp.y);
        let ax, ay, lim;
        if (mag > 0.08) {
          ax = (inp.x * HUMAN_SPEED - p.vx) * 5; ay = (inp.y * HUMAN_SPEED - p.vy) * 5; lim = ACC * 1.4;
        } else {
          ax = -p.vx * 2; ay = -p.vy * 2; lim = ACC * 0.7;   // Stick los = sanft abbremsen
        }
        const a = Math.hypot(ax, ay);
        if (a > lim) { ax = ax / a * lim; ay = ay / a * lim; }
        p.ax = ax; p.ay = ay;
        if (inp.dash) {
          inp.dash = false;
          let ux = inp.x, uy = inp.y;
          if (Math.hypot(ux, uy) < 0.2) [ux, uy] = inp.aim || p.face;
          this.dash(p, ux, uy);
        }
        const sp = Math.hypot(p.vx, p.vy);
        if (sp > 10) p.face = [p.vx / sp, p.vy / sp];
      }
    }
    for (let s = 0; s < SUB; s++) {
      for (const p of P) {
        if (!p.alive) continue;
        p.vx += p.ax * DT; p.vy += p.ay * DT;
        const damp = 1 - FRICTION * DT;
        p.vx *= damp; p.vy *= damp;
        const sp = Math.hypot(p.vx, p.vy), lim = p.dashing ? 260 : 120;
        if (sp > lim) { p.vx = p.vx / sp * lim; p.vy = p.vy / sp * lim; }
        p.x += p.vx * DT; p.y += p.vy * DT;
      }
      const alive = P.filter((p) => p.alive);
      for (let a = 0; a < alive.length; a++)
        for (let b = a + 1; b < alive.length; b++) this.collide(alive[a], alive[b]);
    }
    if (this.star) {
      for (const p of P) {
        if (p.alive && Math.hypot(p.x - this.star[0], p.y - this.star[1]) < PR + 4) {
          p.heavy = 4 * FPS;
          this.star = null;
          this.starTimer = Math.round(this.r.uniform(7, 10) * FPS);
          this.events.push(["power", p.i]);
          break;
        }
      }
    }
    for (const p of P) {
      if (!p.alive) continue;
      if (Math.hypot(p.x - CX, p.y - CY) > r + 2) {
        p.alive = false;
        p.fall = this.f;
        this.outOrder.push(p.i);
        this.events.push(["out", p.i]);
      }
    }
    this.f++;
    const left = P.filter((p) => p.alive);
    if (left.length <= 1 || this.f >= MAX_SECONDS * FPS) this.finish();
  }

  finish() {
    const alive = this.pucks.filter((p) => p.alive)
      .sort((a, b) => Math.hypot(a.x - CX, a.y - CY) - Math.hypot(b.x - CX, b.y - CY))
      .map((p) => p.i);
    const order = [...this.outOrder, ...alive.slice(1).reverse()];
    const winner = alive.length ? alive[0] : order.pop();
    this.ranking = [winner, ...order.reverse()];
    this.over = true;
  }

  dash(p, ux, uy) {
    if (p.cd > 0) return false;
    const d = Math.hypot(ux, uy) || 1;
    ux /= d; uy /= d;
    p.vx += ux * DASH; p.vy += uy * DASH;
    p.cd = DASH_CD;
    p.dashing = Math.round(0.35 * FPS);
    p.face = [ux, uy];
    this.events.push(["dash", p.i]);
    return true;
  }

  decide(p, r) {
    const skill = this.bots[p.i].skill;
    const R = this.r;
    p.think = R.int(3, 7) + Math.round((1 - skill) * 4);
    const dx = p.x - CX, dy = p.y - CY, dist = Math.hypot(dx, dy) || 1;
    const enemies = this.pucks.filter((q) => q.alive && q !== p);
    let tx = CX, ty = CY, mode = "center";
    for (const q of enemies) {
      const rx = p.x - q.x, ry = p.y - q.y, rd = Math.hypot(rx, ry) || 1;
      const closing = (q.vx * rx + q.vy * ry) / rd;
      if (q.dashing && rd < 40 && closing > 80 && R.random() < 0.25 + 0.4 * skill) {
        const side = R.random() < 0.5 ? 1 : -1;
        let nx = -ry / rd * side, ny = rx / rd * side;
        if (nx * -dx + ny * -dy < 0) { nx = -nx; ny = -ny; }
        p.ax = nx * ACC; p.ay = ny * ACC;
        p.think = R.int(4, 8);
        return;
      }
    }
    if (dist > r - 22) mode = "save";
    else {
      let best = -1e9, victim = null;
      for (const q of enemies) {
        const qd = Math.hypot(q.x - CX, q.y - CY), gap = Math.hypot(q.x - p.x, q.y - p.y);
        const score = qd / r * 50 - gap * 0.4 + R.uniform(0, 12) + (q.i === p.grudge ? 20 : 0);
        if (score > best) { best = score; victim = q; }
      }
      if (this.star && Math.hypot(this.star[0] - p.x, this.star[1] - p.y) < 45 && !p.heavy) {
        [tx, ty] = this.star; mode = "star";
      } else if (victim) {
        const vx = victim.x - CX, vy = victim.y - CY, vd = Math.hypot(vx, vy) || 1;
        const ox = vx / vd, oy = vy / vd;
        tx = victim.x - ox * 22; ty = victim.y - oy * 22; mode = "attack";
        const gx = victim.x - p.x, gy = victim.y - p.y, gd = Math.hypot(gx, gy) || 1;
        const align = (gx * ox + gy * oy) / gd;
        if (gd < 46 && align > 0.55 && p.cd === 0 && R.random() < 0.5 + 0.5 * skill) {
          const err = R.gauss(0, 0.32 - 0.2 * skill), ca = Math.cos(err), sa = Math.sin(err);
          const ux = gx / gd, uy = gy / gd;
          this.dash(p, ux * ca - uy * sa, ux * sa + uy * ca);
        }
      }
    }
    const mx = tx - p.x, my = ty - p.y, md = Math.hypot(mx, my) || 1;
    const wvx = mx / md * Math.min(110, md * 3), wvy = my / md * Math.min(110, md * 3);
    const ax = (wvx - p.vx) * 4, ay = (wvy - p.vy) * 4, a = Math.hypot(ax, ay) || 1;
    const k = ACC * (mode === "save" ? 1.2 : 1.0) * (0.8 + 0.2 * skill) / a;
    p.ax = ax * k; p.ay = ay * k;
    const sp = Math.hypot(p.vx, p.vy);
    if (sp > 10) p.face = [p.vx / sp, p.vy / sp];
  }

  collide(a, b) {
    const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy);
    if (d >= 2 * PR || d === 0) return;
    const nx = dx / d, ny = dy / d;
    const ma = a.heavy ? 3 : 1, mb = b.heavy ? 3 : 1;
    const rel = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny;
    const overlap = 2 * PR - d;
    a.x -= nx * overlap * mb / (ma + mb); a.y -= ny * overlap * mb / (ma + mb);
    b.x += nx * overlap * ma / (ma + mb); b.y += ny * overlap * ma / (ma + mb);
    if (rel <= 0) return;
    const j = (1 + 0.95) * rel / (1 / ma + 1 / mb);
    a.vx -= j / ma * nx; a.vy -= j / ma * ny;
    b.vx += j / mb * nx; b.vy += j / mb * ny;
    b.lastHit = [a.i, this.f]; a.lastHit = [b.i, this.f];
    a.grudge = b.i; b.grudge = a.i;
    if (rel > 70) {
      const hitter = (a.vx * nx + a.vy * ny) > (b.vx * -nx + b.vy * -ny) ? a : b;
      hitter.hits++;
      this.events.push(["hit", hitter.i]);
    }
  }

  // Kompakter Zustand fuer das Netz (ganze Zahlen, ~150 Bytes)
  snapshot() {
    return {
      f: this.f,
      r: Math.round(this.radius * 10),
      s: this.star ? this.star.map(Math.round) : null,
      p: this.pucks.map((p) => [
        Math.round(p.x * 10), Math.round(p.y * 10), p.alive ? 1 : 0, p.fall ?? -1,
        p.heavy > 0 ? 1 : 0, p.dashing > 0 ? 1 : 0, Math.round(p.face[0] * 100), Math.round(p.face[1] * 100), p.cd,
        Math.round(p.vx), Math.round(p.vy),
      ]),
      e: this.events,
    };
  }
}
