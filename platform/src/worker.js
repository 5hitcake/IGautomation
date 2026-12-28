// ARCADE RIVALS – Online-Plattform (SUMO ICE, BLOCK STACK, ...)
//
// Worker:      /api/profile, /api/leaderboard, /api/match, /ws/<raum>
// Matchmaker:  ein Durable Object, verteilt Spieler auf den gerade offenen Raum
// Room:        ein Durable Object pro Runde: Lobby (30 s), Bots auffuellen, Spiel rechnen, Punkte
// Store:       ein Durable Object mit SQLite: Profile und Ergebnisse (Ranglisten)
import { DurableObject } from "cloudflare:workers";
import { SumoGame, FPS } from "../public/js/sumo.js";
import { BlockGame } from "../public/js/blockstack.js";
import { SnakeGame } from "../public/js/snakes.js";
import { MazeGame } from "../public/js/coinmaze.js";
import { PongGame } from "../public/js/quadpong.js";
import { BombGame } from "../public/js/bombgrid.js";
import { LavaGame } from "../public/js/lavaclimb.js";
import { botSkill, dailyGame, DAILY_PLAN, GAMES } from "../public/js/games.js";
import { checkName, botName, COLORS, FACES } from "./names.js";

const POINTS = [10, 5, 2, 0];
const ENGINES = { sumoice: SumoGame, blockstack: BlockGame, snakes: SnakeGame, coinmaze: MazeGame, quadpong: PongGame, bombgrid: BombGame, lavaclimb: LavaGame };
const gameKey = (g) => (g && ENGINES[g] ? g : "sumoice");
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

const store = (env) => env.STORE.get(env.STORE.idFromName("main"));
export const auth = (env, id, token) => (id && token ? store(env).auth(String(id), String(token)) : null);

async function profile(request, env) {
  const body = await request.json().catch(() => ({}));
  const { status, data } = await store(env).saveProfile(body);
  return json(data, status);
}

async function leaderboard(request, env) {
  const url = new URL(request.url);
  const period = ["day", "week", "all"].includes(url.searchParams.get("period")) ? url.searchParams.get("period") : "day";
  const data = await store(env).leaderboard(period, url.searchParams.get("public") === "1", request.headers.get("x-player-id") || "");
  return json(data);
}

// Private Party: 5 Zeichen, Kleinbuchstaben/Ziffern (aus dem Einladungslink)
function partyCode(v) { return /^[a-z0-9]{5}$/.test(v || "") ? v : ""; }
const dailyOn = (env) => env.DAILY_MODE === "on";
// naechste Mitternacht deutscher Zeit (ms)
function nextBerlinMidnight(now = Date.now()) {
  const wall = (ms) => Date.parse(new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Berlin", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(ms)).replace(" ", "T") + "Z");
  const off = wall(now) - now;
  const d = new Date(wall(now)); d.setUTCHours(24, 0, 0, 0);
  return d.getTime() - off;
}
const lobbySeconds = (env, party) => (party ? Number(env.PARTY_SECONDS || 60) : Number(env.LOBBY_SECONDS || 30));

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    if (path === "/api/profile" && request.method === "POST") return profile(request, env);
    if (path === "/api/leaderboard") return leaderboard(request, env);
    if (path === "/api/config") {
      return json({ daily: dailyOn(env), game: dailyGame(), plan: DAILY_PLAN, nextChange: nextBerlinMidnight() });
    }
    if (path === "/api/daily") {   // Tages-Top-10 (nur Spieler, die der Veroeffentlichung zugestimmt haben) fuer die Mitternachts-Story
      const day = /^\d{4}-\d{2}-\d{2}$/.test(url.searchParams.get("day") || "") ? url.searchParams.get("day") : berlinPeriods().day;
      const data = await store(env).daily(day);
      const game = DAILY_PLAN[new Date(day + "T12:00:00Z").getUTCDay()];
      return json({ day, daily: dailyOn(env), game, title: GAMES[game].title, ...data });
    }
    if (path === "/api/match") {
      const mm = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      const party = partyCode(url.searchParams.get("party"));
      const g = dailyOn(env) ? dailyGame() : gameKey(url.searchParams.get("g"));   // Spiel des Tages: nur dieses Spiel
      return mm.fetch(`https://mm/next?g=${g}${party ? `&party=${party}` : ""}`);
    }
    const m = path.match(/^\/ws\/([a-z0-9-]{8,40})$/);
    if (m) {
      if (request.headers.get("upgrade") !== "websocket") return new Response("WebSocket erwartet", { status: 426 });
      const room = env.ROOM.get(env.ROOM.idFromName(m[1]));
      return room.fetch(request);   // Spiel steht in ?g=
    }
    return env.ASSETS.fetch(request);
  },
};

// ---------------------------------------------------------------------------
export class Matchmaker extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.open = {};   // Spiel -> { room, created, count }
  }

  async fetch(request) {
    const q = new URL(request.url).searchParams;
    const g = gameKey(q.get("g")), party = partyCode(q.get("party"));
    const key = party ? `${g}|${party}` : g;   // Partys haben eigene Raeume, alle anderen landen gemeinsam im offenen Raum
    const lobbyMs = lobbySeconds(this.env, party) * 1000;
    const now = Date.now();
    for (const [k, v] of Object.entries(this.open)) if (now - v.created > 600000) delete this.open[k];
    let o = this.open[key];
    // Neuer Raum, wenn der offene voll ist oder sein Countdown fast abgelaufen
    if (!o || o.count >= 4 || now - o.created > lobbyMs - 4000) {
      o = this.open[key] = { room: crypto.randomUUID(), created: now, count: 0 };
    }
    o.count++;
    return json({ room: o.room, game: g, party });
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
    this.kind = null;
  }

  async fetch(request) {
    if (!this.kind) {
      const q = new URL(request.url).searchParams;
      this.kind = gameKey(q.get("g"));
      this.party = partyCode(q.get("party"));
    }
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
    return this.slots.map((s) => s && { name: s.name, color: s.color, face: s.face, bot: s.bot, left: !!s.left, w: s.warm || 0 });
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
        this.lobbyEnds = Date.now() + lobbySeconds(this.env, this.party) * 1000;
        this.timer = setInterval(() => this.lobbyTick(), 250);
      }
      this.send(conn.ws, { t: "seat", seat, game: this.kind });
      this.lobbyTick();
      return;
    }
    if (msg.t === "warm" && conn.slot >= 0 && this.phase === "lobby") {   // Lobby-Minispiel: Punkte fuer alle sichtbar
      const n = Math.floor(Number(msg.n));
      if (Number.isFinite(n) && this.slots[conn.slot]) this.slots[conn.slot].warm = Math.max(0, Math.min(99999, n));
      return;
    }
    if (msg.t === "in" && conn.slot >= 0 && this.game && this.phase === "play" && !this.slots[conn.slot].bot) {
      this.game.input(conn.slot, msg);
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
      if (this.game && !s.bot) this.game.bots[conn.slot] = { skill: botSkill(this.kind) };  // Bot uebernimmt
      if (this.slots.every((x) => !x || !x.ws)) this.shutdown();
    }
  }

  lobbyTick() {
    if (this.phase !== "lobby") return;
    const humans = this.slots.filter(Boolean).length;
    const left = Math.max(0, this.lobbyEnds - Date.now());
    if (humans === 4 || left === 0) return this.start();
    this.broadcast({ t: "lobby", slots: this.publicSlots(), left: Math.ceil(left / 1000), game: this.kind, party: this.party || "" });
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
      this.slots[i] = { id: null, name, color, face: Math.floor(rand() * FACES), bot: true, skill: botSkill(this.kind, rand), ws: null };
    }
    this.game = new ENGINES[this.kind](this.seed, this.slots.map((s) => (s.bot ? { skill: s.skill } : null)));
    this.phase = "countdown";
    this.goAt = Date.now() + COUNTDOWN_S * 1000;
    this.broadcast({ t: "start", slots: this.publicSlots(), go: COUNTDOWN_S, game: this.kind });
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
    const stats = g.stats();
    this.broadcast({ t: "end", ranking: g.ranking, points, stats, slots: this.publicSlots(), mult, seconds: Math.round(g.f / FPS), game: this.kind });
    const rows = [];
    g.ranking.forEach((seat, place) => {
      const s = this.slots[seat];
      if (!s.bot) rows.push({ player: s.id, place: place + 1, points: points[seat], humans });
    });
    if (rows.length) await store(this.env).addResults(this.matchId, rows, this.kind);
    setTimeout(() => this.shutdown(), 5000);
  }

  shutdown() {
    clearInterval(this.timer);
    for (const s of this.slots) if (s && s.ws) try { s.ws.close(1000, "Runde vorbei"); } catch { /* weg */ }
  }
}

// ---------------------------------------------------------------------------
// Profile + Ergebnisse in der eingebauten SQLite-Datenbank eines Durable Objects
// (braucht keine eigene D1-Datenbank und keine zusaetzlichen Token-Rechte).
export class Store extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(`
      CREATE TABLE IF NOT EXISTS players (
        id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, token_hash TEXT NOT NULL,
        color INTEGER NOT NULL DEFAULT 0, face INTEGER NOT NULL DEFAULT 0,
        public_ok INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS results (
        id INTEGER PRIMARY KEY AUTOINCREMENT, match_id TEXT NOT NULL, player_id TEXT NOT NULL,
        place INTEGER NOT NULL, points INTEGER NOT NULL, humans INTEGER NOT NULL,
        day TEXT NOT NULL, week TEXT NOT NULL, played_at INTEGER NOT NULL);
      CREATE INDEX IF NOT EXISTS results_day ON results(day);
      CREATE INDEX IF NOT EXISTS results_week ON results(week);
      CREATE INDEX IF NOT EXISTS results_player ON results(player_id);`);
    if (!this.sql.exec("PRAGMA table_info(players)").toArray().some((c) => c.name === "source")) {
      this.sql.exec("ALTER TABLE players ADD COLUMN source TEXT");   // Herkunft beim ersten Besuch (Tageszahlen)
    }
    if (!this.sql.exec("PRAGMA table_info(results)").toArray().some((c) => c.name === "game")) {
      this.sql.exec("ALTER TABLE results ADD COLUMN game TEXT");   // welches Spiel (fuer die Tagesliste)
    }
    // Testprofile aus dem Live-Test (Namen QATEST*/QAPROBE* sind fuer Spieler gesperrt) entfernen
    this.sql.exec(`DELETE FROM results WHERE player_id IN (SELECT id FROM players WHERE name LIKE 'QATEST%' OR name LIKE 'QAPROBE%');
      DELETE FROM players WHERE name LIKE 'QATEST%' OR name LIKE 'QAPROBE%';`);
  }

  first(q, ...args) { return this.sql.exec(q, ...args).toArray()[0] || null; }

  async auth(id, token) {
    const row = this.first("SELECT id, name, color, face, public_ok, token_hash FROM players WHERE id = ?", id);
    if (!row || row.token_hash !== (await sha256(token))) return null;
    delete row.token_hash;
    return row;
  }

  async saveProfile(body) {
    const check = checkName(body.name);
    if (!check.ok) return { status: 400, data: { error: check.reason } };
    const color = Math.max(0, Math.min(COLORS.length - 1, body.color | 0));
    const face = Math.max(0, Math.min(FACES - 1, body.face | 0));
    const publicOk = body.public_ok ? 1 : 0;
    const me = body.id && body.token ? await this.auth(String(body.id), String(body.token)) : null;
    const clash = this.first("SELECT id FROM players WHERE name = ? COLLATE NOCASE", check.name);
    if (clash && (!me || clash.id !== me.id)) return { status: 409, data: { error: "This name is already taken" } };
    if (me) {
      this.sql.exec("UPDATE players SET name = ?, color = ?, face = ?, public_ok = ? WHERE id = ?", check.name, color, face, publicOk, me.id);
      return { status: 200, data: { id: me.id, token: body.token, name: check.name, color, face, public_ok: publicOk } };
    }
    const id = crypto.randomUUID(), token = randomToken();
    const source = /^[a-z0-9.-]{1,40}$/.test(String(body.source || "")) ? String(body.source) : null;
    this.sql.exec("INSERT INTO players (id, name, token_hash, color, face, public_ok, created_at, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
      id, check.name, await sha256(token), color, face, publicOk, Date.now(), source);
    return { status: 200, data: { id, token, name: check.name, color, face, public_ok: publicOk } };
  }

  addResults(matchId, rows, game = "sumoice") {
    const { day, week } = berlinPeriods();
    const now = Date.now();
    for (const r of rows) {
      this.sql.exec("INSERT INTO results (match_id, player_id, place, points, humans, day, week, played_at, game) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        matchId, r.player, r.place, r.points, r.humans, day, week, now, game);
    }
  }

  daily(day) {
    const players = this.first("SELECT COUNT(DISTINCT player_id) AS n FROM results WHERE day = ?", day)?.n ?? 0;
    const top = this.sql.exec(`SELECT p.name, p.color, p.face, SUM(r.points) AS points, SUM(r.place = 1) AS wins, COUNT(*) AS games
      FROM results r JOIN players p ON p.id = r.player_id WHERE r.day = ? AND p.public_ok = 1
      GROUP BY p.id ORDER BY points DESC, wins DESC, games ASC, MIN(r.played_at) ASC LIMIT 10`, day).toArray();
    const rounds = this.first("SELECT COUNT(DISTINCT match_id) AS n FROM results WHERE day = ?", day)?.n ?? 0;
    const together = this.first("SELECT COUNT(DISTINCT match_id) AS n FROM results WHERE day = ? AND humans > 1", day)?.n ?? 0;
    const fresh = this.first(`SELECT COUNT(*) AS n FROM (SELECT player_id, MIN(day) AS d FROM results GROUP BY player_id)
      WHERE d = ?`, day)?.n ?? 0;
    // Herkunft der neuen Spieler (erster Besuch: Instagram, TikTok, Reddit, itch.io, Freunde ...)
    const sources = Object.fromEntries(this.sql.exec(`SELECT COALESCE(p.source, 'unknown') AS s, COUNT(*) AS n
      FROM (SELECT player_id, MIN(day) AS d FROM results GROUP BY player_id) f JOIN players p ON p.id = f.player_id
      WHERE f.d = ? GROUP BY s ORDER BY n DESC`, day).toArray().map((r) => [r.s, r.n]));
    return { players, rounds, together, fresh, sources, top };
  }

  leaderboard(period, publicOnly, me) {
    const { day, week } = berlinPeriods();
    const cond = [], args = [];
    if (period === "day") { cond.push("r.day = ?"); args.push(day); }
    if (period === "week") { cond.push("r.week = ?"); args.push(week); }
    if (publicOnly) cond.push("p.public_ok = 1");
    const where = cond.length ? "WHERE " + cond.join(" AND ") : "";
    const rows = this.sql.exec(`SELECT p.id, p.name, p.color, p.face, p.public_ok, SUM(r.points) AS points,
        SUM(r.place = 1) AS wins, COUNT(*) AS games
      FROM results r JOIN players p ON p.id = r.player_id ${where}
      GROUP BY p.id ORDER BY points DESC, wins DESC, games ASC, MIN(r.played_at) ASC LIMIT 500`, ...args).toArray()
      .map((r, k) => ({ rank: k + 1, ...r }));
    const strip = ({ id, ...r }) => r;
    const mine = rows.find((r) => r.id === me);
    return { period, day, week, top: rows.slice(0, 20).map(strip), me: mine ? strip(mine) : null };
  }
}
