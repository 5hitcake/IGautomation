// ARCADE RIVALS – Browser-Client: Profil, Lobby, Live-Spiel, Ergebnis, Rangliste
import { W, H, FPS } from "./sumo.js";
import { COLORS, FACES } from "./looks.js";
import * as R from "./render.js";
import { sfx, setMuted, isMuted } from "./sound.js";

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
let draft = { color: me?.color ?? Math.floor(Math.random() * COLORS.length), face: me?.face ?? 0 };

function preview(canvas, color, face, scale = 4) {
  const c = canvas.getContext("2d");
  canvas.width = 24; canvas.height = 24;
  c.clearRect(0, 0, 24, 24);
  R.puck(c, 12, 12, color, face, [0, 1]);
  canvas.style.width = canvas.style.height = `${24 * scale}px`;
}

function buildSetup() {
  $("#name").value = me?.name || "";
  $("#public_ok").checked = !!me?.public_ok;
  const sw = $("#colors");
  sw.innerHTML = "";
  COLORS.forEach((c, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "swatch"; b.style.background = c; b.ariaLabel = `Color ${i + 1}`;
    b.onclick = () => { draft.color = i; refreshSetup(); };
    sw.append(b);
  });
  const fc = $("#faces");
  fc.innerHTML = "";
  for (let i = 0; i < FACES; i++) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "face";
    const cv = document.createElement("canvas");
    b.append(cv);
    b.onclick = () => { draft.face = i; refreshSetup(); };
    fc.append(b);
  }
  refreshSetup();
}

function refreshSetup() {
  [...$("#colors").children].forEach((b, i) => b.classList.toggle("on", i === draft.color));
  [...$("#faces").children].forEach((b, i) => { b.classList.toggle("on", i === draft.face); preview(b.firstChild, draft.color, i, 2); });
  preview($("#preview"), draft.color, draft.face, 5);
}

$("#setup-form").onsubmit = async (e) => {
  e.preventDefault();
  $("#setup-error").textContent = "";
  const body = { id: me?.id, token: me?.token, name: $("#name").value, color: draft.color, face: draft.face, public_ok: $("#public_ok").checked };
  const r = await fetch("/api/profile", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) { $("#setup-error").textContent = data.error || "Something went wrong"; return; }
  me = data; store.set(me);
  goHome();
};
$("#name").oninput = (e) => { e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9_-]/g, "").slice(0, 12); };

function goHome() {
  if (!me) { buildSetup(); show("setup"); return; }
  $("#home-name").textContent = me.name;
  preview($("#home-puck"), me.color, me.face, 5);
  show("home");
}

$("#btn-play").onclick = () => play();
$("#btn-board").onclick = () => board("day");
$("#btn-edit").onclick = () => { draft = { color: me.color, face: me.face }; buildSetup(); show("setup"); };
$("#btn-back").onclick = () => goHome();
$("#btn-mute").onclick = () => { setMuted(!isMuted()); $("#btn-mute").textContent = isMuted() ? "🔇" : "🔊"; };
$("#btn-mute").textContent = isMuted() ? "🔇" : "🔊";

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

function fit() {
  const s = Math.max(1, Math.min(window.innerWidth / W, window.innerHeight / H));
  const k = s >= 2 ? Math.floor(s) : s;
  canvas.style.width = `${W * k}px`; canvas.style.height = `${H * k}px`;
}
window.addEventListener("resize", fit);
fit();

let game = null;

function play() {
  show("play");
  $("#over").hidden = true;
  if (game) game.close();
  game = new Match();
}
$("#btn-again").onclick = () => play();
$("#btn-menu").onclick = () => { if (game) game.close(); game = null; document.body.dataset.phase = ""; goHome(); };

class Match {
  constructor() {
    this.phase = "connect";
    this.slots = [null, null, null, null];
    this.seat = -1;
    this.left = 30;
    this.snaps = [];
    this.fx = { splashes: [] };
    this.input = { x: 0, y: 0, dash: false, sent: 0, lx: 9, ly: 9 };
    this.closed = false;
    this.t0 = performance.now();
    this.connect();
    this.raf = requestAnimationFrame((t) => this.frame(t));
  }

  async connect(attempt = 0) {
    const r = await fetch("/api/match");
    const { room } = await r.json();
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/${room}`);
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
    if (m.t === "start") { this.slots = m.slots; this.phase = "countdown"; this.goAt = performance.now() + m.go * 1000; this.lastCount = -1; }
    if (m.t === "s") {
      const st = decode(m);
      for (const [type, who] of m.e) {
        if (type === "out") { const p = st.p[who]; this.fx.splashes.push({ f: st.f, x: p.x, y: p.y }); sfx(who === this.seat ? "lose" : "splash"); if (who === this.seat) navigator.vibrate?.(200); }
        if (type === "hit") sfx("hit");
        if (type === "dash" && who === this.seat) sfx("dash");
        if (type === "power") sfx("power");
      }
      st.at = performance.now();
      this.snaps.push(st);
      if (this.snaps.length > 30) this.snaps.shift();
      if (this.phase === "countdown" && st.f > 0) this.phase = "play";
    }
    if (m.t === "end") {
      this.result = m; this.slots = m.slots; this.phase = "end"; this.endAt = performance.now();
      sfx(m.ranking[0] === this.seat ? "win" : "end");
      setTimeout(() => { if (game === this) $("#over").hidden = false; }, 1200);
    }
  }

  // Zustand zum Zeichnen: ~2 Ticks Puffer, dazwischen linear interpolieren
  view(now) {
    const S = this.snaps;
    if (!S.length) return null;
    const last = S[S.length - 1];
    const target = last.f - 2 + Math.min(1.5, (now - last.at) / (1000 / FPS));
    let a = S[0], b = last;
    for (let k = S.length - 1; k > 0; k--) if (S[k - 1].f <= target) { a = S[k - 1]; b = S[k]; break; }
    const span = b.f - a.f || 1, u = Math.max(0, Math.min(1, (target - a.f) / span));
    return {
      ...b,
      f: Math.round(a.f + (b.f - a.f) * u),
      r: a.r + (b.r - a.r) * u,
      p: b.p.map((pb, i) => {
        const pa = a.p[i];
        if (!pb.alive && pa.alive) return { ...pa, alive: true };
        return { ...pb, x: pa.x + (pb.x - pa.x) * u, y: pa.y + (pb.y - pa.y) * u };
      }),
    };
  }

  frame(now) {
    if (this.closed) return;
    document.body.dataset.phase = this.phase;
    const t = (now - this.t0) / 1000;
    if (this.phase === "connect" || this.phase === "retry") {
      R.drawLobby(ctx, this.slots, -1, this.left, t);
    } else if (this.phase === "lobby") {
      R.drawLobby(ctx, this.slots, this.seat, this.left, t);
    } else if (this.phase === "countdown" || this.phase === "play") {
      const st = this.view(now);
      if (st) R.drawGame(ctx, st, this.slots, this.seat, t, this.fx);
      if (this.phase === "countdown" || (st && st.f < 15)) {
        const n = Math.max(0, Math.ceil((this.goAt - now) / 1000));
        if (n !== this.lastCount) { this.lastCount = n; sfx(n > 0 ? "count" : "go"); }
        if (now - this.goAt < 700) R.countdown(ctx, n);
      }
      this.sendInput(now);
    } else if (this.phase === "end") {
      if (now - this.endAt < 1200) {
        const st = this.view(now);
        if (st) R.drawGame(ctx, st, this.slots, this.seat, t, this.fx);
        R.text(ctx, W / 2, 120, "SPLASH!", R.GOLD, { scale: 3, center: true, shadow: R.INK });
      } else R.drawResult(ctx, this.result, this.slots, this.seat, t);
    } else if (this.phase === "lost") {
      R.rect(ctx, 0, 0, W - 1, H - 1, R.BG);
      R.text(ctx, W / 2, 140, "CONNECTION LOST", "#ff6a6a", { center: true });
      $("#over").hidden = false;
    }
    this.raf = requestAnimationFrame((tt) => this.frame(tt));
  }

  sendInput(now) {
    if (this.phase !== "play" || !this.ws || this.ws.readyState !== 1) return;
    const i = this.input;
    const changed = Math.abs(i.x - i.lx) > 0.05 || Math.abs(i.y - i.ly) > 0.05;
    if (i.dash || (changed && now - i.sent > 33) || now - i.sent > 250) {
      this.ws.send(JSON.stringify({ t: "in", x: +i.x.toFixed(2), y: +i.y.toFixed(2), d: i.dash ? 1 : 0 }));
      i.dash = false; i.sent = now; i.lx = i.x; i.ly = i.y;
    }
  }

  close() {
    this.closed = true;
    cancelAnimationFrame(this.raf);
    try { this.ws?.close(); } catch { /* egal */ }
  }
}

function decode(m) {
  return {
    f: m.f, r: m.r / 10, s: m.s,
    p: m.p.map(([x, y, alive, fall, heavy, dashing, dx, dy, cd]) => ({ x: x / 10, y: y / 10, alive: !!alive, fall, heavy: !!heavy, dashing: !!dashing, dx: dx / 100, dy: dy / 100, cd })),
  };
}

// ---------------------------------------------------------------- Steuerung
// Touch: irgendwo ziehen = lenken (virtueller Stick), DASH-Knopf = rammen
const stick = { id: null, ox: 0, oy: 0 };
const knob = $("#stick");
const pad = $("#pad");
pad.addEventListener("pointerdown", (e) => {
  if (e.target.closest("#dash")) return;
  stick.id = e.pointerId; stick.ox = e.clientX; stick.oy = e.clientY;
  pad.setPointerCapture(e.pointerId);
  knob.hidden = false; knob.style.left = `${e.clientX}px`; knob.style.top = `${e.clientY}px`;
  knob.firstElementChild.style.transform = "translate(-50%,-50%)";
});
pad.addEventListener("pointermove", (e) => {
  if (e.pointerId !== stick.id || !game) return;
  const dx = e.clientX - stick.ox, dy = e.clientY - stick.oy, d = Math.hypot(dx, dy), max = 44;
  const k = d > max ? max / d : 1;
  game.input.x = (dx * k) / max; game.input.y = (dy * k) / max;
  knob.firstElementChild.style.transform = `translate(calc(-50% + ${dx * k}px), calc(-50% + ${dy * k}px))`;
});
const release = (e) => {
  if (e.pointerId !== stick.id) return;
  stick.id = null; knob.hidden = true;
  if (game) { game.input.x = 0; game.input.y = 0; }
};
pad.addEventListener("pointerup", release);
pad.addEventListener("pointercancel", release);
$("#dash").addEventListener("pointerdown", (e) => { e.preventDefault(); if (game) game.input.dash = true; navigator.vibrate?.(20); });

// Tastatur: Pfeile/WASD + Leertaste
const keys = new Set();
const KEYMAP = { ArrowLeft: [-1, 0], KeyA: [-1, 0], ArrowRight: [1, 0], KeyD: [1, 0], ArrowUp: [0, -1], KeyW: [0, -1], ArrowDown: [0, 1], KeyS: [0, 1] };
function keyInput() {
  if (!game) return;
  let x = 0, y = 0;
  for (const k of keys) if (KEYMAP[k]) { x += KEYMAP[k][0]; y += KEYMAP[k][1]; }
  const d = Math.hypot(x, y) || 1;
  game.input.x = x / d; game.input.y = y / d;
}
window.addEventListener("keydown", (e) => {
  if (document.body.dataset.screen !== "play") return;
  if (e.code === "Space") { if (game) game.input.dash = true; e.preventDefault(); return; }
  if (KEYMAP[e.code]) { keys.add(e.code); keyInput(); e.preventDefault(); }
});
window.addEventListener("keyup", (e) => { if (keys.delete(e.code)) keyInput(); });

goHome();
