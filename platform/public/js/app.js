// ARCADE RIVALS – Browser-Client: Profil, Lobby, Live-Spiel, Ergebnis, Rangliste
import { W, H, FPS } from "./sumo.js";
import { COLORS, EYES, HATS, HAT_LIST, HAT_COLORS, packLook, unpackLook } from "./looks.js";
import * as R from "./render.js";
import { sfx, setMuted, isMuted, music, stopMusic } from "./sound.js";
import { GAMES, DAILY_PLAN, WEEKDAYS, berlinWeekday } from "./games.js";
import { StackClient } from "./client_stack.js";
import { SnakeClient } from "./client_snakes.js";
import { MazeClient } from "./client_maze.js";
import { PongClient } from "./client_pong.js";
import { BombClient } from "./client_bomb.js";
import { LavaClient } from "./client_lava.js";
import { SCREEN_SIGN } from "./render_pong.js";
import { clampPad } from "./quadpong.js";

const $ = (s) => document.querySelector(s);
const screens = ["setup", "home", "play", "board"];
function show(name) {
  for (const s of screens) $(`#${s}`).hidden = s !== name;
  document.body.dataset.screen = name;
}

// ---------------------------------------------------------------- Profil
const store = {
  get() { try { return JSON.parse(localStorage.getItem("ar_profile")); } catch { return null; } },
  set(p) { localStorage.setItem("ar_profile", JSON.stringify(p)); },
};
let me = store.get();
// Linkshaender-Einstellung (nur auf diesem Geraet): Knopf links, Joystick/Kreuz rechts
const applyLefty = () => document.body.classList.toggle("lefty", localStorage.getItem("ar_lefty") === "1");
applyLefty();
const newDraft = (p) => { const [eye, hat, tint] = unpackLook(p?.face ?? 0); return { color: p?.color ?? Math.floor(Math.random() * COLORS.length), eye, hat, tint }; };
const draftFace = (eye = draft.eye, hat = draft.hat) => packLook(eye, hat, draft.tint);
let draft = newDraft(me);

function preview(canvas, color, face, scale = 4) {
  const c = canvas.getContext("2d");
  canvas.width = 24; canvas.height = 30;   // oben Platz fuer Hut/Frisur
  c.clearRect(0, 0, 24, 30);
  R.puck(c, 12, 19, color, face, [0, 1]);
  canvas.style.width = `${24 * scale}px`; canvas.style.height = `${30 * scale}px`;
}

function buildSetup() {
  $("#name").value = me?.name || "";
  $("#public_ok").checked = !!me?.public_ok;
  $("#lefty").checked = localStorage.getItem("ar_lefty") === "1";
  const sw = $("#colors");
  sw.innerHTML = "";
  COLORS.forEach((c, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "swatch"; b.style.background = c; b.ariaLabel = `Color ${i + 1}`;
    b.onclick = () => { draft.color = i; refreshSetup(); };
    sw.append(b);
  });
  const pick = (box, n, key, label) => {
    box.innerHTML = "";
    for (let i = 0; i < n; i++) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "face"; b.ariaLabel = label(i);
      b.append(document.createElement("canvas"));
      b.onclick = () => { draft[key] = i; refreshSetup(); };
      box.append(b);
    }
  };
  pick($("#faces"), EYES, "eye", (i) => `Eyes ${i + 1}`);
  pick($("#hats"), HATS, "hat", (i) => HAT_LIST[i].name.toLowerCase());
  const tc = $("#hatcolors");
  tc.innerHTML = "";
  HAT_COLORS.forEach((c, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "swatch" + (c ? "" : " auto"); b.ariaLabel = c ? `Hat color ${i}` : "Standard hat color";
    if (c) b.style.background = c; else b.textContent = "A";
    b.onclick = () => { draft.tint = i; refreshSetup(); };
    tc.append(b);
  });
  refreshSetup();
}

function refreshSetup() {
  [...$("#colors").children].forEach((b, i) => b.classList.toggle("on", i === draft.color));
  [...$("#faces").children].forEach((b, i) => { b.classList.toggle("on", i === draft.eye); preview(b.firstChild, draft.color, packLook(i, 0), 2); });
  [...$("#hats").children].forEach((b, i) => { b.classList.toggle("on", i === draft.hat); preview(b.firstChild, draft.color, draftFace(draft.eye, i), 2); });
  [...$("#hatcolors").children].forEach((b, i) => b.classList.toggle("on", i === draft.tint));
  $("#hatcolor-box").hidden = !draft.hat;
  preview($("#preview"), draft.color, draftFace(), 5);
}

$("#setup-form").onsubmit = async (e) => {
  e.preventDefault();
  $("#setup-error").textContent = "";
  const body = { id: me?.id, token: me?.token, name: $("#name").value, color: draft.color, face: draftFace(), public_ok: $("#public_ok").checked,
    source: localStorage.getItem("ar_src") || "" };
  const r = await fetch("/api/profile", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) { $("#setup-error").textContent = data.error || "Something went wrong"; return; }
  me = data; store.set(me);
  if (pendingParty) { const p = pendingParty; pendingParty = null; party = p.code; localStorage.setItem("ar_lefty", $("#lefty").checked ? "1" : "0"); applyLefty(); play(p.game); return; }
  localStorage.setItem("ar_lefty", $("#lefty").checked ? "1" : "0"); applyLefty();
  goHome();
};
$("#name").oninput = (e) => { e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9_-]/g, "").slice(0, 12); };

function goHome() {
  if (!me) { buildSetup(); show("setup"); return; }
  $("#home-name").textContent = me.name;
  preview($("#home-puck"), me.color, me.face, 5);
  show("home");
}

// Spiele-Auswahl: alle Spiele, oder (Server-Schalter DAILY_MODE) nur das Spiel des Tages
let config = { daily: false };
function gameButton(key) {
  const g = GAMES[key], b = document.createElement("button");
  b.className = "big"; b.textContent = `▶ Play ${g.title}`;
  b.onclick = () => play(key);
  const help = document.createElement("p");
  help.className = "rules"; help.innerHTML = g.help;
  return [b, help];
}
function renderGames() {
  const gl = $("#gamelist");
  gl.innerHTML = "";
  if (!config.daily) { for (const key of Object.keys(GAMES)) gl.append(...gameButton(key)); return; }
  const head = document.createElement("p");
  head.className = "daily-head"; head.textContent = "🎮 GAME OF THE DAY";
  gl.append(head, ...gameButton(config.game));
  const wd = DAILY_PLAN.indexOf(config.game) >= 0 ? berlinWeekday() : 0;
  const next = document.createElement("p");
  next.className = "fine";
  next.innerHTML = "Coming up: " + [1, 2, 3].map((k) => `${WEEKDAYS[(wd + k) % 7]} ${GAMES[DAILY_PLAN[(wd + k) % 7]].title}`).join(" · ")
    + "<br>New game every day at midnight (German time).";
  gl.append(next);
}
async function loadConfig() {
  try {
    const r = await fetch("/api/config");
    if (r.ok) config = await r.json();
  } catch { /* offline: alle Spiele */ }
  renderGames();
  clearTimeout(loadConfig.timer);
  if (config.daily && config.nextChange) loadConfig.timer = setTimeout(loadConfig, Math.max(5000, config.nextChange - Date.now() + 3000));
}
renderGames();
$("#btn-board").onclick = () => board("day");
$("#btn-edit").onclick = () => { draft = newDraft(me); buildSetup(); show("setup"); };
$("#btn-back").onclick = () => goHome();
function muteLabels() { for (const b of ["#btn-mute", "#btn-mute2"]) $(b).textContent = isMuted() ? "🔇" : "🔊"; }
for (const b of ["#btn-mute", "#btn-mute2"]) $(b).onclick = () => { setMuted(!isMuted()); muteLabels(); };
muteLabels();

// ---------------------------------------------------------------- Rangliste
document.querySelectorAll("[data-period]").forEach((b) => (b.onclick = () => board(b.dataset.period)));

async function board(period) {
  show("board");
  document.querySelectorAll("[data-period]").forEach((b) => b.classList.toggle("on", b.dataset.period === period));
  const list = $("#board-list");
  list.textContent = "…";
  const r = await fetch(`/api/leaderboard?period=${period}`, { headers: me ? { "x-player-id": me.id } : {} });
  const data = await r.json();
  list.innerHTML = "";
  if (!data.top.length) { list.innerHTML = `<li class="empty">No games yet – be the first!</li>`; }
  const row = (e, mine) => {
    const li = document.createElement("li");
    if (mine) li.className = "mine";
    const cv = document.createElement("canvas");
    preview(cv, e.color, e.face, 1);
    li.innerHTML = `<b>${e.rank}</b>`;
    li.append(cv);
    const n = document.createElement("span"); n.className = "n"; n.textContent = e.name;
    const p = document.createElement("span"); p.className = "p"; p.textContent = `${e.points} PTS`;
    const w = document.createElement("small"); w.textContent = `${e.wins}W / ${e.games}G`;
    li.append(n, w, p);
    return li;
  };
  data.top.forEach((e) => list.append(row(e, me && e.name === me.name)));
  if (data.me && data.me.rank > 20) { const gap = document.createElement("li"); gap.className = "empty"; gap.textContent = "…"; list.append(gap, row(data.me, true)); }
}

// ---------------------------------------------------------------- Spiel
const canvas = $("#screen");
const ctx = canvas.getContext("2d");
canvas.width = W; canvas.height = H;

const TOUCH = matchMedia("(pointer: coarse)").matches || "ontouchstart" in window;
const PANEL = 170;   // Hoehe des Steuerfelds unter dem Spielbild (nur Touch)
function fit() {
  const panel = TOUCH ? PANEL : 0;
  document.body.classList.toggle("touch", TOUCH);
  const s = Math.min(window.innerWidth / W, (window.innerHeight - panel) / H);
  const k = !TOUCH && s >= 2 ? Math.floor(s) : s;
  canvas.style.width = `${Math.floor(W * k)}px`; canvas.style.height = `${Math.floor(H * k)}px`;
  // Einladen-Knopf rechts oben im Bild, neben dem Countdown (nicht ueber dem Bedienfeld)
  const inv = $("#btn-invite");
  if (inv) {
    const left = (window.innerWidth - Math.floor(W * k)) / 2;
    inv.style.right = `${Math.max(4, left + 2 * k)}px`;
    inv.style.top = `${Math.round(56 * k)}px`;
  }
}
window.addEventListener("resize", fit);
fit();

let game = null;

let lastKind = "sumoice";
let party = "";   // private Party (aus Einladungslink oder selbst erstellt); leer = offener Raum
function play(kind = lastKind) {
  if (config.daily && GAMES[config.game]) kind = config.game;   // Spiel des Tages
  lastKind = kind;
  show("play");
  requestAnimationFrame(() => joyShow(0, 0));
  music("lobby");
  $("#over").hidden = true;
  const label = GAMES[kind].button;
  $("#dashwrap .label").textContent = label;
  $("#dash").ariaLabel = label;
  document.body.dataset.game = kind;
  if (game) game.close();
  game = new Match(kind, party);
}

// ---------------------------------------------------------------- Teilen / Freunde einladen
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { t.hidden = true; }, 2600);
}
// Eigenes Teilen-Menue: WhatsApp/Telegram/SMS oeffnen direkt die App (klappt auch im Instagram-Browser,
// wo das Teilen-Menue des Handys fehlt); "More apps" nutzt das System-Menue, wenn vorhanden.
function shareLink(url, text, title = "Share ARCADE RIVALS") {
  const msg = `${text} ${url}`;
  $("#share-title").textContent = title;
  $("#share-wa").href = `https://wa.me/?text=${encodeURIComponent(msg)}`;
  $("#share-tg").href = `https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(text)}`;
  $("#share-sms").href = `sms:?&body=${encodeURIComponent(msg)}`;
  $("#share-more").hidden = !navigator.share;
  $("#share-copy").onclick = async () => {
    try { await navigator.clipboard.writeText(msg); toast("Link copied!"); }
    catch { prompt("Copy this link:", url); }
    $("#sharebox").hidden = true;
  };
  $("#share-more").onclick = async () => {
    try { await navigator.share({ title: "ARCADE RIVALS", text, url }); } catch { /* abgebrochen */ }
    $("#sharebox").hidden = true;
  };
  $("#sharebox").hidden = false;
}
$("#share-close").onclick = () => { $("#sharebox").hidden = true; };
$("#sharebox").onclick = (e) => { if (e.target.id === "sharebox") $("#sharebox").hidden = true; };
for (const id of ["share-wa", "share-tg", "share-sms"]) $(`#${id}`).addEventListener("click", () => setTimeout(() => { $("#sharebox").hidden = true; }, 300));
$("#btn-share").onclick = () => shareLink(location.origin + "/", "Play ARCADE RIVALS with me – free online mini games!");
$("#btn-invite").onclick = () => {
  if (!party) {   // neue Party fuer dieses Spiel: eigener Raum, Freunde kommen ueber den Link dazu
    party = Array.from(crypto.getRandomValues(new Uint8Array(5)), (b) => "abcdefghjkmnpqrstuvwxyz23456789"[b % 31]).join("");
    play(lastKind);
  }
  const url = `${location.origin}/?party=${party}&g=${lastKind}`;
  shareLink(url, `Join my ${GAMES[lastKind].title} party on ARCADE RIVALS!`, "Invite friends to your party");
};
$("#btn-again").onclick = () => play();
// Nach dem Spiel: Freund herausfordern (Platz + Spiel im Text, Link direkt zum selben Spiel)
$("#btn-challenge").onclick = () => {
  const m = game && game.result;
  const title = GAMES[lastKind].title;
  const place = m ? m.ranking.indexOf(game.seat) : -1;
  const rank = ["1st", "2nd", "3rd", "4th"][place] || "";
  const text = rank === "1st" ? `I just won ${title} on ARCADE RIVALS 🏆 Can you beat me?`
    : rank === "4th" ? `${title} on ARCADE RIVALS got me this time 😅 Can you do better? 🎮`
      : rank ? `I got ${rank} place in ${title} on ARCADE RIVALS – bet you can't do better! 🎮`
      : `Play ${title} with me on ARCADE RIVALS! 🎮`;
  shareLink(`${location.origin}/?g=${lastKind}`, text, "Challenge a friend");
};
$("#btn-menu").onclick = () => { party = ""; if (game) game.close(); game = null; stopMusic(); document.body.dataset.phase = ""; goHome(); };

class Match {
  constructor(kind, party = "") {
    this.kind = kind;
    this.party = party;
    this.meta = GAMES[kind];
    this.cl = kind === "blockstack" ? new StackClient() : kind === "snakes" ? new SnakeClient() : kind === "coinmaze" ? new MazeClient() : kind === "quadpong" ? new PongClient() : kind === "bombgrid" ? new BombClient() : kind === "lavaclimb" ? new LavaClient() : new SumoClient();
    this.phase = "connect";
    this.slots = [null, null, null, null];
    this.seat = -1;
    this.left = 30;
    this.input = { x: 0, y: 0, dash: false, acts: [], turns: [], sent: 0, lx: 9, ly: 9 };
    this.closed = false;
    // Lobby-Minispiel: Stick/Kreuz im Kreis drehen (+5 pro Runde) und Knopf hämmern (+1)
    this.warm = { score: 0, best: Number(localStorage.getItem("ar_warm_best") || 0), heat: 0, dir: null, ang: null, acc: 0, sent: 0, sentAt: 0 };
    this.t0 = performance.now();
    this.connect();
    this.raf = requestAnimationFrame((t) => this.frame(t));
  }

  async connect(attempt = 0) {
    const r = await fetch(`/api/match?g=${this.kind}${this.party ? `&party=${this.party}` : ""}`);
    const { room } = await r.json();
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/${room}?g=${this.kind}${this.party ? `&party=${this.party}` : ""}`);
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ t: "hello", id: me.id, token: me.token }));
    ws.onmessage = (ev) => this.onMessage(JSON.parse(ev.data), attempt);
    ws.onclose = () => { if (!this.closed && this.phase !== "end" && this.phase !== "retry") this.phase = "lost"; };
  }

  onMessage(m, attempt) {
    if (m.t === "full") { this.phase = "retry"; this.ws.close(); if (attempt < 5) setTimeout(() => this.connect(attempt + 1), 300); return; }
    if (m.t === "error") { this.error = m.msg; this.phase = "lost"; if (/Profil|profile/i.test(m.msg)) { localStorage.removeItem("ar_profile"); me = null; } return; }
    if (m.t === "seat") { this.seat = m.seat; this.phase = "lobby"; sfx("join"); }
    if (m.t === "lobby") {
      const before = this.slots.filter(Boolean).length;
      this.slots = m.slots; this.left = m.left;
      if (this.slots.filter(Boolean).length > before && before) sfx("join");
    }
    if (m.t === "start") {
      music(this.kind); this.slots = m.slots; this.phase = "countdown"; this.goAt = performance.now() + m.go * 1000; this.lastCount = -1;
      // Warm-up-Eingaben (Drehen am Kreuz, Tippen) duerfen nicht ins Spiel rutschen
      this.input.turns.length = 0; this.input.dash = false; this.input.slide = 0;
      if (!HOLD_GAMES.has(this.kind) || stick.id === null) { this.input.x = 0; this.input.y = 0; }
    }
    if (m.t === "s") {
      const st = this.cl.decode(m);
      this.cl.onSnap(this, st, m);
      if (this.phase === "countdown" && st.f > 0) {
        this.phase = "play";
        this.input.turns.splice(0, this.input.turns.length - 1);   // im Countdown nur die letzte Richtung zaehlt
      }
    }
    if (m.t === "end") {
      this.result = m; this.slots = m.slots; this.phase = "end"; this.endAt = performance.now();
      stopMusic();
      sfx(m.ranking[0] === this.seat ? "win" : "end");
      setTimeout(() => { if (game === this) $("#over").hidden = false; }, 1200);
    }
  }

  warmAdd(n) {
    const w = this.warm;
    w.score += n; w.heat = Math.min(1.2, w.heat + n * 0.06);
    if (w.score > w.best) { w.best = w.score; localStorage.setItem("ar_warm_best", String(w.best)); }
  }

  warmSpin(dx, dy) {   // Winkel des Daumens; volle Umdrehung (egal welche Richtung) = Punkte
    const w = this.warm;
    if (Math.hypot(dx, dy) < 10) return;
    const a = Math.atan2(dy, dx);
    w.dir = [dx / Math.hypot(dx, dy), dy / Math.hypot(dx, dy)];
    if (w.ang !== null) {
      let d = a - w.ang;
      if (d > Math.PI) d -= 2 * Math.PI;
      if (d < -Math.PI) d += 2 * Math.PI;
      if (Math.sign(d) !== Math.sign(w.acc) && Math.abs(w.acc) < 1) w.acc = 0;
      w.acc += d;
      if (Math.abs(w.acc) >= 2 * Math.PI) { w.acc -= Math.sign(w.acc) * 2 * Math.PI; this.warmAdd(5); sfx("rot"); navigator.vibrate?.(12); }
    }
    w.ang = a;
  }

  warmTick(now) {
    const w = this.warm, dt = Math.min(0.05, (now - (w.last || now)) / 1000);
    w.last = now;
    w.heat = Math.max(0, w.heat - dt * 0.15);
    if (this.input.dash) { this.input.dash = false; this.warmAdd(1); sfx("move"); }
    if (w.score !== w.sent && now - w.sentAt > 500 && this.ws?.readyState === 1) {
      w.sent = w.score; w.sentAt = now;
      this.ws.send(JSON.stringify({ t: "warm", n: w.score }));
    }
  }

  frame(now) {
    if (this.closed) return;
    document.body.dataset.phase = this.phase;
    const t = (now - this.t0) / 1000;
    if (this.phase === "connect" || this.phase === "retry") {
      R.drawLobby(ctx, this.slots, -1, this.left, t, this.meta.title, this.meta.rule);
    } else if (this.phase === "lobby") {
      this.warmTick(now);
      R.drawLobby(ctx, this.slots, this.seat, this.left, t, this.meta.title, this.meta.rule, this.warm, this.party);
    } else if (this.phase === "countdown" || this.phase === "play") {
      this.cl.draw(ctx, this, now, t);
      const f = this.cl.st?.f ?? 0;
      if (this.phase === "countdown" || f < 15) {
        const n = Math.max(0, Math.ceil((this.goAt - now) / 1000));
        if (n !== this.lastCount) { this.lastCount = n; sfx(n > 0 ? "count" : "go"); }
        if (now - this.goAt < 700) R.countdown(ctx, n);
      }
      this.cl.sendInput(this, now);
    } else if (this.phase === "end") {
      if (now - this.endAt < 1200) {
        this.cl.draw(ctx, this, now, t);
        R.text(ctx, W / 2, 120, this.cl.endText, R.GOLD, { scale: 3, center: true, shadow: R.INK });
      } else R.drawResult(ctx, this.result, this.slots, this.seat, t, this.meta.title);
    } else if (this.phase === "lost") {
      R.rect(ctx, 0, 0, W - 1, H - 1, R.BG);
      R.text(ctx, W / 2, 140, "CONNECTION LOST", "#ff6a6a", { center: true });
      $("#over").hidden = false;
    }
    this.raf = requestAnimationFrame((tt) => this.frame(tt));
  }

  close() {
    this.closed = true;
    cancelAnimationFrame(this.raf);
    try { this.ws?.close(); } catch { /* egal */ }
  }
}

// SUMO ICE im Browser: letzter Server-Stand, hochgerechnet; eigener Puck vorhergesagt
class SumoClient {
  constructor() { this.snaps = []; this.fx = { splashes: [] }; this.endText = "SPLASH!"; this.st = null; }

  decode(m) {
    return {
      f: m.f, r: m.r / 10, s: m.s,
      p: m.p.map(([x, y, alive, fall, heavy, dashing, dx, dy, cd, vx, vy]) => ({ x: x / 10, y: y / 10, alive: !!alive, fall, heavy: !!heavy, dashing: !!dashing, dx: dx / 100, dy: dy / 100, cd, vx: vx || 0, vy: vy || 0 })),
    };
  }

  onSnap(match, st, m) {
    const seat = match.seat;
    for (const [type, who] of m.e) {
      if (type === "out") { const p = st.p[who]; this.fx.splashes.push({ f: st.f, x: p.x, y: p.y }); sfx(who === seat ? "lose" : "splash"); if (who === seat) navigator.vibrate?.(200); }
      if (type === "hit") sfx("hit");
      if (type === "dash" && who === seat) sfx("dash");
      if (type === "power") sfx("power");
    }
    st.at = performance.now();
    const mine = st.p[seat];
    if (mine) { const btn = $("#dash"); btn.classList.toggle("ready", mine.alive && mine.cd === 0); btn.classList.toggle("cooling", !mine.alive || mine.cd > 0); }
    this.snaps.push(st);
    if (this.snaps.length > 30) this.snaps.shift();
    this.st = st;
  }

  draw(ctx, match, now, t) {
    const st = this.view(match, now);
    if (st) R.drawGame(ctx, st, match.slots, match.seat, t, this.fx, match.phase === "end" ? null : match.input);
  }

  // Zustand zum Zeichnen: letzter Server-Stand, mit Geschwindigkeit hochgerechnet (kein Puffer).
  // Der eigene Puck wird zusaetzlich mit der eigenen Eingabe vorhergesagt, damit er sofort reagiert.
  view(match, now) {
    const S = this.snaps;
    if (!S.length) return null;
    const last = S[S.length - 1];
    const el = Math.min(0.06, (now - last.at) / 1000);
    this.shown ||= [];
    const p = last.p.map((pb, i) => {
      if (!pb.alive) { this.shown[i] = null; return pb; }
      let vx = pb.vx, vy = pb.vy, lead = el;
      if (i === match.seat && match.phase === "play") {
        const inp = match.input, m = Math.hypot(inp.x, inp.y);
        const tvx = m > 0.08 ? inp.x * 115 : 0, tvy = m > 0.08 ? inp.y * 115 : 0;
        vx += (tvx - vx) * 0.35; vy += (tvy - vy) * 0.35;
        lead += 0.05;
      }
      const tx = pb.x + vx * lead, ty = pb.y + vy * lead;
      const prev = this.shown[i];
      let x = tx, y = ty;
      if (prev && Math.hypot(tx - prev.x, ty - prev.y) < 14) { x = prev.x + (tx - prev.x) * 0.6; y = prev.y + (ty - prev.y) * 0.6; }
      this.shown[i] = { x, y };
      return { ...pb, x, y };
    });
    return { ...last, p };
  }

  sendInput(match, now) {
    if (match.phase !== "play" || !match.ws || match.ws.readyState !== 1) return;
    const i = match.input;
    const changed = Math.abs(i.x - i.lx) > 0.05 || Math.abs(i.y - i.ly) > 0.05;
    if (Math.hypot(i.x, i.y) > 0.3) { i.aim = [i.x, i.y]; i.aimAt = now; }
    if (i.dash || (changed && now - i.sent > 33) || now - i.sent > 250) {
      const msg = { t: "in", x: +i.x.toFixed(2), y: +i.y.toFixed(2), d: i.dash ? 1 : 0 };
      if (i.dash && i.aim && now - i.aimAt < 600) { msg.ax = +i.aim[0].toFixed(2); msg.ay = +i.aim[1].toFixed(2); }
      match.ws.send(JSON.stringify(msg));
      i.dash = false; i.sent = now; i.lx = i.x; i.ly = i.y;
    }
  }

}

// ---------------------------------------------------------------- Steuerung
// Touch: irgendwo ziehen = lenken (virtueller Stick), DASH-Knopf = rammen
// Der Daumen kann links irgendwo aufsetzen; der Ursprung wandert mit, wenn man ueber den Rand
// hinauszieht. So zeigt die Richtung immer dorthin, wohin der Daumen gerade schiebt.
const stick = { id: null, ox: 0, oy: 0 };
const SLIDE_GAIN = 1.6;   // Quad Pong: Schlaegerweg = 1,6 x Daumenweg (ganze Bahn mit ca. 4 cm Daumenweg)
const pad = $("#pad");
const dashBtn = $("#dash");
const MAX = 36;
function joyShow(x, y) {
  // Hebel kippt um den Drehpunkt im Sockel: seitlich drehen, vor/zurueck verkuerzen
  $("#joyLever").style.transform = `translateY(${y * 7}px) rotate(${x * 20}deg) scaleY(${1 - Math.abs(y) * 0.14})`;
}
// Steuerkreuz: Richtung = wo der Daumen relativ zur Kreuzmitte liegt (die ganze linke Haelfte zaehlt).
// Jeder Wechsel der Richtung ist sofort eine Kurve; Gleiten von Taste zu Taste geht ohne Absetzen.
const TURN_GAMES = new Set(["snakes", "coinmaze", "bombgrid"]);   // jeder Tipp = eine Kurve
const WALK_GAMES = new Set(["bombgrid"]);            // halten = laufen, loslassen = stehen bleiben (-1)
const HOLD_GAMES = new Set(["blockstack"]);
const X_ONLY_GAMES = new Set(["quadpong", "lavaclimb"]);         // Joystick nur links/rechts (stufenlos: wenig kippen = langsam)           // gehaltene Richtung wirkt wie ein Stick (mit Wiederholung)
const DPAD_GAMES = new Set([...TURN_GAMES, ...HOLD_GAMES]);
const dpadKeys = [...document.querySelectorAll("#dpad .cross i")];
const DPAD_CLS = ["u", "r", "d", "l"];
function dpadDir(e) {
  const r = $("#dpad .cross").getBoundingClientRect();
  const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
  if (Math.hypot(dx, dy) < r.width * 0.12) return -1;   // Mitte: nichts
  return Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 1 : 3) : (dy > 0 ? 2 : 0);
}
function dpadShow(d) {
  dpadKeys.forEach((k) => k.classList.toggle("on", k.classList.contains(DPAD_CLS[d])));
  $("#dpad .cross").dataset.d = DPAD_CLS[d] || "";
}
function dpadPress(d) {
  if (d === stick.dir) return;
  if (game && HOLD_GAMES.has(game.kind)) {   // Block Stack: ← → schieben (halten = wiederholen), ↓ schneller, ↑ fallen lassen
    stick.dir = d;
    dpadShow(d);
    game.input.x = d === 1 ? 1 : d === 3 ? -1 : 0;
    game.input.y = d === 2 ? 1 : d === 0 ? -1 : 0;
    if (d >= 0) navigator.vibrate?.(8);
    return;
  }
  if (d < 0) return;   // Mitte des Kreuzes: Richtung bleibt (erst Loslassen stoppt)
  stick.dir = d;
  dpadShow(d);
  if (game && game.phase !== "lobby") game.input.turns.push(d);   // in der Lobby dreht man nur fuers Warm-up
  navigator.vibrate?.(8);
}
// Die ganze Knopf-Haelfte des Bedienfelds zaehlt als Knopf (auch knapp daneben getippt).
function onButtonSide(e) {
  const r = pad.getBoundingClientRect(), mid = r.left + r.width / 2;
  return document.body.classList.contains("lefty") ? e.clientX < mid : e.clientX > mid;
}
function pressButton() {
  dashBtn.classList.add("down");
  setTimeout(() => dashBtn.classList.remove("down"), 120);
  if (game) game.input.dash = true;
  navigator.vibrate?.(20);
}
pad.addEventListener("pointerdown", (e) => {
  if (e.target.closest("#dash, #btn-mute2, #btn-invite")) return;
  if (onButtonSide(e)) { e.preventDefault(); pressButton(); return; }
  stick.id = e.pointerId; stick.ox = e.clientX; stick.oy = e.clientY; stick.dir = -1; stick.lx = e.clientX; stick.rev = 0;
  stick.pad0 = null;
  if (game) game.warm.ang = null;
  pad.setPointerCapture(e.pointerId);
  if (game && DPAD_GAMES.has(game.kind)) dpadPress(dpadDir(e));
});
pad.addEventListener("pointermove", (e) => {
  if (e.pointerId !== stick.id || !game) return;
  if (game.phase === "lobby") {
    const r = (DPAD_GAMES.has(game.kind) ? $("#dpad .cross") : $("#joy")).getBoundingClientRect();
    game.warmSpin(e.clientX - (r.left + r.width / 2), e.clientY - (r.top + r.height / 2));
  }
  if (DPAD_GAMES.has(game.kind)) { dpadPress(dpadDir(e)); return; }
  if (game.kind === "quadpong" && game.phase !== "lobby") {
    // Schieberegler: der Schlaeger laeuft 1:1 mit dem Daumen (SLIDE_GAIN x die Strecke auf dem Bildschirm)
    const my = game.cl.fx.myPad;
    if (my == null) return;
    if (stick.pad0 == null) { stick.pad0 = my; stick.ox = e.clientX; }
    const k = canvas.getBoundingClientRect().width / W;   // Bildschirm-Pixel pro Spiel-Pixel
    const raw = stick.pad0 + SCREEN_SIGN[game.seat] * (e.clientX - stick.ox) * SLIDE_GAIN / k;
    const to = clampPad(raw);
    if (to !== raw) { stick.pad0 = to; stick.ox = e.clientX; }   // am Rand: Gegenrichtung greift sofort
    game.input.padTo = to;
    const lean = Math.max(-1, Math.min(1, (e.clientX - (stick.lx ?? e.clientX)) / 4));
    stick.lx = e.clientX;
    joyShow(lean, 0);
    return;
  }
  if (game.kind === "lavaclimb" && game.phase !== "lobby") {
    // Schieberegler: Daumenweg wird zu Laufweg (die Figur laeuft ihn so schnell sie kann ab)
    const k = canvas.getBoundingClientRect().width / W;
    const step = e.clientX - (stick.lx ?? e.clientX);
    stick.lx = e.clientX;
    game.input.slide = Math.max(-40, Math.min(40, (game.input.slide || 0) + step * SLIDE_GAIN / k));
    joyShow(Math.max(-1, Math.min(1, step / 4)), 0);
    return;
  }
  if (X_ONLY_GAMES.has(game.kind)) {   // nur die Seitwaerts-Bewegung zaehlt; Ursprung wandert seitlich mit
    let dx = e.clientX - stick.ox;
    // Gegenbewegung bremst sofort: schon 3 px zurueck = Stopp (Ursprung springt unter den Daumen)
    const step = e.clientX - (stick.lx ?? e.clientX);
    stick.lx = e.clientX;
    if (dx && step && Math.sign(step) !== Math.sign(dx)) {
      stick.rev = (stick.rev || 0) + Math.abs(step);
      if (stick.rev >= 3) { stick.ox = e.clientX; dx = 0; stick.rev = 0; }
    } else if (step) stick.rev = 0;
    if (Math.abs(dx) > MAX) { stick.ox = e.clientX - Math.sign(dx) * MAX; dx = Math.sign(dx) * MAX; }
    const m = Math.abs(dx) / MAX;
    // schnell ansprechend: kleine Totzone, volles Tempo schon ab gut halber Auslenkung
    game.input.x = m < 0.08 ? 0 : Math.sign(dx) * Math.min(1, 0.3 + 0.7 * (m - 0.08) / 0.5);
    game.input.y = 0;
    joyShow(game.input.x, 0);
    return;
  }
  let dx = e.clientX - stick.ox, dy = e.clientY - stick.oy;
  const d = Math.hypot(dx, dy);
  if (d > MAX) {   // Ursprung nachziehen
    stick.ox = e.clientX - (dx / d) * MAX; stick.oy = e.clientY - (dy / d) * MAX;
    dx = (dx / d) * MAX; dy = (dy / d) * MAX;
  }
  const m = Math.min(1, Math.hypot(dx, dy) / MAX), mm = m < 0.12 ? 0 : 0.3 + 0.7 * m;
  const n = Math.hypot(dx, dy) || 1;
  game.input.x = (dx / n) * mm; game.input.y = (dy / n) * mm;
  joyShow(game.input.x, game.input.y);
});
const release = (e) => {
  if (e.pointerId !== stick.id) return;
  if (game && WALK_GAMES.has(game.kind) && stick.dir >= 0 && game.phase !== "lobby") game.input.turns.push(-1);
  stick.id = null; stick.dir = -1;
  joyShow(0, 0); dpadShow(-1);
  if (game) { game.input.x = 0; game.input.y = 0; game.input.padTo = null; }
  stick.pad0 = null;
};
pad.addEventListener("pointerup", release);
pad.addEventListener("pointercancel", release);
dashBtn.addEventListener("pointerdown", (e) => {
  e.preventDefault(); e.stopPropagation();
  dashBtn.classList.add("down");
  if (game) game.input.dash = true;
  navigator.vibrate?.(20);
});
for (const ev of ["pointerup", "pointercancel", "pointerleave"]) dashBtn.addEventListener(ev, () => dashBtn.classList.remove("down"));

// Tastatur: Pfeile/WASD + Leertaste
const keys = new Set();
const heldDirs = new Set();
const KEYMAP = { ArrowLeft: [-1, 0], KeyA: [-1, 0], ArrowRight: [1, 0], KeyD: [1, 0], ArrowUp: [0, -1], KeyW: [0, -1], ArrowDown: [0, 1], KeyS: [0, 1] };
function keyInput() {
  if (!game) return;
  let x = 0, y = 0;
  for (const k of keys) if (KEYMAP[k]) { x += KEYMAP[k][0]; y += KEYMAP[k][1]; }
  const d = Math.hypot(x, y) || 1;
  game.input.x = x / d; game.input.y = y / d;
  joyShow(game.input.x, game.input.y);
}
window.addEventListener("keydown", (e) => {
  if (document.body.dataset.screen !== "play") return;
  if (game?.kind === "blockstack") {   // Tetris-typisch: oben drehen, Leertaste fallen lassen
    const one = { ArrowUp: "cw", KeyW: "cw", KeyX: "cw", KeyZ: "ccw", Space: "h" }[e.code];
    if (one) { if (!e.repeat) game.input.acts.push(one); e.preventDefault(); return; }
  }
  if (game && TURN_GAMES.has(game.kind)) {   // Pfeile/WASD = abbiegen (jeder Tastendruck eine Kurve)
    const d = { ArrowUp: 0, KeyW: 0, ArrowRight: 1, KeyD: 1, ArrowDown: 2, KeyS: 2, ArrowLeft: 3, KeyA: 3 }[e.code];
    if (d !== undefined) { if (!e.repeat) game.input.turns.push(d); heldDirs.add(e.code); e.preventDefault(); return; }
  }
  if (e.code === "Space") { if (game) game.input.dash = true; e.preventDefault(); return; }
  if (KEYMAP[e.code]) { keys.add(e.code); keyInput(); e.preventDefault(); }
});
window.addEventListener("keyup", (e) => {
  if (heldDirs.delete(e.code) && game && WALK_GAMES.has(game.kind) && !heldDirs.size) game.input.turns.push(-1); if (keys.delete(e.code)) keyInput(); });

// Herkunft beim allerersten Besuch merken (nur fuer die Tageszahlen, wird mit dem Profil gespeichert)
function detectSource() {
  const q = new URLSearchParams(location.search), ua = navigator.userAgent;
  let ref = ""; try { ref = document.referrer ? new URL(document.referrer).hostname : ""; } catch { /* leer */ }
  const src = (q.get("src") || "").toLowerCase();
  if (src === "itch" || /itch\.(io|zone)$/.test(ref)) return "itch";
  if (/^[a-z0-9_-]{1,30}$/.test(src)) return src.replace(/_/g, "-");   // eigene Links, z. B. ?src=ig_ad (Werbung)
  if (q.has("party")) return "party";
  if (q.has("g")) return "challenge";
  if (/Instagram/.test(ua) || /instagram\.com$/.test(ref)) return "instagram";
  if (/musical_ly|BytedanceWebview|TikTok|trill_/i.test(ua) || /tiktok\.com$/.test(ref)) return "tiktok";
  if (/Reddit/i.test(ua) || /(reddit\.com|redd\.it)$/.test(ref)) return "reddit";
  if (/FBAN|FBAV|FB_IAB/.test(ua) || /facebook\.com$/.test(ref)) return "facebook";
  if (/WhatsApp/i.test(ua)) return "whatsapp";
  if (/(^|\.)(google|bing|duckduckgo|yahoo|ecosia)\./.test(ref)) return "search";
  if (ref && ref !== location.hostname) return ref.replace(/^www\./, "").slice(0, 40).toLowerCase();
  return "direct";
}
if (!localStorage.getItem("ar_src")) localStorage.setItem("ar_src", detectSource());

// Einladungslink (?party=abcde&g=spiel): direkt in die Party, ggf. nach dem Profil-Anlegen
let pendingParty = null;
{
  const q = new URLSearchParams(location.search);
  const code = q.get("party") || "", g = q.get("g") || "";
  if (/^[a-z0-9]{5}$/.test(code) && GAMES[g]) pendingParty = { code, game: g };
  if (q.has("party")) history.replaceState(null, "", "/");
}
loadConfig().then(() => {
  if (pendingParty && me) { party = pendingParty.code; const g = pendingParty.game; pendingParty = null; play(g); }
  else goHome();
});

