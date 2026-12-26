// ARCADE RIVALS – Online-Plattform (Prototyp mit SUMO ICE)
//
// Worker:      /api/profile, /api/leaderboard, /api/match, /ws/<raum>
// Matchmaker:  ein Durable Object, verteilt Spieler auf den gerade offenen Raum
// Room:        ein Durable Object pro Runde: Lobby (30 s), Bots auffuellen, Spiel rechnen, Punkte
// D1:          Profile und Ergebnisse (Ranglisten)
import { DurableObject } from "cloudflare:workers";
import { SumoGame, FPS } from "../public/js/sumo.js";
import { checkName, botName, COLORS, FACES } from "./names.js";

const POINTS = [10, 5, 2, 0];
const COUNTDOWN_S = 3;
const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
});

async function sha256(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function randomToken() {
  const b = new Uint8Array(24);
  crypto.getRandomValues(b);
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}

// Tag und ISO-Woche nach deutscher Zeit
export function berlinPeriods(ms = Date.now()) {
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin" }).format(new Date(ms));
  const d = new Date(day + "T00:00:00Z");
  const wd = (d.getUTCDay() + 6) % 7;
  d.setUTCDate(d.getUTCDate() - wd + 3);
  const year = d.getUTCFullYear();
  const jan4 = new Date(Date.UTC(year, 0, 4));
  const week = 1 + Math.round(((d - jan4) / 86400000 - 3 + ((jan4.getUTCDay() + 6) % 7)) / 7);
  return { day, week: `${year}-W${String(week).padStart(2, "0")}` };
}

export async function auth(env, id, token) {
  if (!id || !token) return null;
  const row = await env.DB.prepare("SELECT id, name, color, face, public_ok, token_hash FROM players WHERE id = ?").bind(id).first();
  if (!row || row.token_hash !== (await sha256(token))) return null;
  delete row.token_hash;
  return row;
}

async function profile(request, env) {
  const body = await request.json().catch(() => ({}));
  const check = checkName(body.name);
  if (!check.ok) return json({ error: check.reason }, 400);
  const color = Math.max(0, Math.min(COLORS.length - 1, body.color | 0));
  const face = Math.max(0, Math.min(FACES - 1, body.face | 0));
  const publicOk = body.public_ok ? 1 : 0;
  const me = await auth(env, body.id, body.token);
  const clash = await env.DB.prepare("SELECT id FROM players WHERE name = ? COLLATE NOCASE").bind(check.name).first();
  if (clash && (!me || clash.id !== me.id)) return json({ error: "This name is already taken" }, 409);
  if (me) {
    await env.DB.prepare("UPDATE players SET name = ?, color = ?, face = ?, public_ok = ? WHERE id = ?")
      .bind(check.name, color, face, publicOk, me.id).run();
    return json({ id: me.id, token: body.token, name: check.name, color, face, public_ok: publicOk });
  }
  const id = crypto.randomUUID(), token = randomToken();
  await env.DB.prepare("INSERT INTO players (id, name, token_hash, color, face, public_ok, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)")
    .bind(id, check.name, await sha256(token), color, face, publicOk, Date.now()).run();
  return json({ id, token, name: check.name, color, face, public_ok: publicOk });
}

async function leaderboard(request, env) {
  const url = new URL(request.url);
  const period = url.searchParams.get("period") || "day";
  const { day, week } = berlinPeriods();
  let where = "", arg = [];
  if (period === "day") { where = "WHERE r.day = ?"; arg = [day]; }
  else if (period === "week") { where = "WHERE r.week = ?"; arg = [week]; }
  const onlyPublic = url.searchParams.get("public") === "1" ? (where ? " AND p.public_ok = 1" : "WHERE p.public_ok = 1") : "";
  const sql = `SELECT p.id, p.name, p.color, p.face, p.public_ok, SUM(r.points) AS points,
      SUM(r.place = 1) AS wins, COUNT(*) AS games
    FROM results r JOIN players p ON p.id = r.player_id ${where}${onlyPublic}
    GROUP BY p.id ORDER BY points DESC, wins DESC, games ASC, MIN(r.played_at) ASC LIMIT 200`;
  const { results } = await env.DB.prepare(sql).bind(...arg).all();
  const me = request.headers.get("x-player-id");
  const rows = results.map((r, k) => ({ rank: k + 1, ...r }));
  const mine = rows.find((r) => r.id === me) || null;
  const strip = ({ id, ...r }) => r;
  return json({ period, day, week, top: rows.slice(0, 20).map(strip), me: mine && strip(mine) });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    if (path === "/api/profile" && request.method === "POST") return profile(request, env);
    if (path === "/api/leaderboard") return leaderboard(request, env);
    if (path === "/api/match") {
      const mm = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      return mm.fetch("https://mm/next");
    }
    const m = path.match(/^\/ws\/([a-z0-9-]{8,40})$/);
    if (m) {
      if (request.headers.get("upgrade") !== "websocket") return new Response("WebSocket erwartet", { status: 426 });
      const room = env.ROOM.get(env.ROOM.idFromName(m[1]));
      return room.fetch(request);
    }
    return env.ASSETS.fetch(request);
  },
};

// ---------------------------------------------------------------------------
export class Matchmaker extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.room = null;
    this.created = 0;
    this.count = 0;
  }

  async fetch() {
    const lobbyMs = Number(this.env.LOBBY_SECONDS || 30) * 1000;
    const now = Date.now();
    // Neuer Raum, wenn der offene voll ist oder sein Countdown fast abgelaufen
    if (!this.room || this.count >= 4 || now - this.created > lobbyMs - 4000) {
      this.room = crypto.randomUUID();
      this.created = now;
      this.count = 0;
    }
    this.count++;
    return json({ room: this.room });
  }
}

// ---------------------------------------------------------------------------
export class Room extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.phase = "lobby";       // lobby -> countdown -> play -> end
    this.slots = [null, null, null, null];
    this.lobbyEnds = 0;
    this.timer = null;
    this.game = null;
    this.matchId = crypto.randomUUID();
    this.seed = Math.floor(Math.random() * 2 ** 31);
  }

  async fetch(request) {
    const [client, server] = Object.values(new WebSocketPair());
    server.accept();
    const conn = { ws: server, slot: -1, budget: 90, last: Date.now() };
    server.addEventListener("message", (ev) => this.onMessage(conn, ev.data).catch((e) => this.send(conn.ws, { t: "error", msg: String(e) })));
    server.addEventListener("close", () => this.onClose(conn));
    server.addEventListener("error", () => this.onClose(conn));
    return new Response(null, { status: 101, webSocket: client });
  }

  send(ws, msg) {
    try { ws.send(JSON.stringify(msg)); } catch { /* Verbindung weg */ }
  }

  broadcast(msg) {
    const text = JSON.stringify(msg);
    for (const s of this.slots) if (s && s.ws) try { s.ws.send(text); } catch { /* weg */ }
  }

  publicSlots() {
    return this.slots.map((s) => s && { name: s.name, color: s.color, face: s.face, bot: s.bot, left: !!s.left });
  }

  async onMessage(conn, data) {
    let msg;
    try { msg = JSON.parse(data); } catch { return; }
    // einfache Drosselung gegen Nachrichtenfluten
    const now = Date.now();
    conn.budget = Math.min(90, conn.budget + (now - conn.last) * 0.06);
    conn.last = now;
    if (--conn.budget < 0) return;

    if (msg.t === "hello" && conn.slot < 0) {
      const me = await auth(this.env, msg.id, msg.token);
      if (!me) return this.send(conn.ws, { t: "error", msg: "Unknown profile – please create a new one" });
      if (this.phase !== "lobby") return this.send(conn.ws, { t: "full" });
      if (this.slots.some((s) => s && s.id === me.id)) return this.send(conn.ws, { t: "full" });
      const seat = this.slots.findIndex((s) => s === null);
      if (seat < 0) return this.send(conn.ws, { t: "full" });
      conn.slot = seat;
      this.slots[seat] = { id: me.id, name: me.name, color: me.color, face: me.face, bot: false, ws: conn.ws };
      if (!this.lobbyEnds) {
        this.lobbyEnds = Date.now() + Number(this.env.LOBBY_SECONDS || 30) * 1000;
        this.timer = setInterval(() => this.lobbyTick(), 250);
      }
      this.send(conn.ws, { t: "seat", seat });
      this.lobbyTick();
      return;
    }
    if (msg.t === "in" && conn.slot >= 0 && this.game && this.phase === "play") {
      this.game.setInput(conn.slot, Number(msg.x) || 0, Number(msg.y) || 0, !!msg.d);
    }
  }

  onClose(conn) {
    if (conn.slot < 0) return;
    const s = this.slots[conn.slot];
    if (!s || s.ws !== conn.ws) return;
    if (this.phase === "lobby") {
      this.slots[conn.slot] = null;
      if (this.slots.every((x) => x === null)) this.shutdown();
      else this.lobbyTick();
    } else {
      s.ws = null;
      s.left = true;
      if (this.game && !s.bot) this.game.bots[conn.slot] = { skill: 0.5 };  // Bot uebernimmt
      if (this.slots.every((x) => !x || !x.ws)) this.shutdown();
    }
  }

  lobbyTick() {
    if (this.phase !== "lobby") return;
    const humans = this.slots.filter(Boolean).length;
    const left = Math.max(0, this.lobbyEnds - Date.now());
    if (humans === 4 || left === 0) return this.start();
    this.broadcast({ t: "lobby", slots: this.publicSlots(), left: Math.ceil(left / 1000) });
  }

  start() {
    clearInterval(this.timer);
    const rand = Math.random;
    const taken = this.slots.filter(Boolean).map((s) => s.name);
    const usedColors = this.slots.filter(Boolean).map((s) => s.color);
    for (let i = 0; i < 4; i++) {
      if (this.slots[i]) continue;
      const name = botName(rand, taken);
      taken.push(name);
      let color = Math.floor(rand() * COLORS.length);
      for (let k = 0; k < COLORS.length && usedColors.includes(color); k++) color = (color + 1) % COLORS.length;
      usedColors.push(color);
      this.slots[i] = { id: null, name, color, face: Math.floor(rand() * FACES), bot: true, skill: 0.35 + rand() * 0.5, ws: null };
    }
    this.game = new SumoGame(this.seed, this.slots.map((s) => (s.bot ? { skill: s.skill } : null)));
    this.phase = "countdown";
    this.goAt = Date.now() + COUNTDOWN_S * 1000;
    this.broadcast({ t: "start", slots: this.publicSlots(), go: COUNTDOWN_S });
    this.broadcast({ t: "s", ...this.game.snapshot() });
    this.timer = setInterval(() => this.tick(), 1000 / FPS);
  }

  tick() {
    if (this.phase === "countdown") {
      if (Date.now() < this.goAt) return;
      this.phase = "play";
    }
    if (this.phase !== "play") return;
    // Server bleibt im Takt, auch wenn ein Intervall verspaetet kommt
    const due = Math.floor((Date.now() - this.goAt) / (1000 / FPS));
    let n = 0;
    while (this.game.f < due && !this.game.over && n++ < 4) {
      this.game.step();
      this.broadcast({ t: "s", ...this.game.snapshot() });
    }
    if (this.game.over) this.end();
  }

  async end() {
    this.phase = "end";
    clearInterval(this.timer);
    const g = this.game;
    const humans = this.slots.filter((s) => !s.bot).length;
    const mult = humans >= 2 ? 2 : 1;
    const points = [0, 0, 0, 0];
    g.ranking.forEach((seat, place) => { if (!this.slots[seat].bot) points[seat] = POINTS[place] * mult; });
    const hits = g.pucks.map((p) => p.hits);
    this.broadcast({ t: "end", ranking: g.ranking, points, hits, slots: this.publicSlots(), mult, seconds: Math.round(g.f / FPS) });
    const { day, week } = berlinPeriods();
    const stmts = [];
    g.ranking.forEach((seat, place) => {
      const s = this.slots[seat];
      if (s.bot) return;
      stmts.push(this.env.DB.prepare(
        "INSERT INTO results (match_id, player_id, place, points, humans, day, week, played_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
      ).bind(this.matchId, s.id, place + 1, points[seat], humans, day, week, Date.now()));
    });
    if (stmts.length) await this.env.DB.batch(stmts);
    setTimeout(() => this.shutdown(), 5000);
  }

  shutdown() {
    clearInterval(this.timer);
    for (const s of this.slots) if (s && s.ws) try { s.ws.close(1000, "Runde vorbei"); } catch { /* weg */ }
  }
}
