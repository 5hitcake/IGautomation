import test from "node:test";
import assert from "node:assert/strict";
import { PongGame, FPS, MAX_SECONDS, SIZE } from "../public/js/quadpong.js";
import { view, SCREEN_SIGN, AX0, AY0 } from "../public/js/render_pong.js";
import { stats as human } from "./human_pong.mjs";

const bots = (s = 0.5) => [0, 1, 2, 3].map(() => ({ skill: s }));

test("Bot-Runden enden mit einem Sieger und gueltiger Rangfolge", () => {
  const secs = [];
  for (let seed = 1; seed <= 40; seed++) {
    const g = new PongGame(seed, bots(0.5));
    while (!g.over) g.step();
    assert.deepEqual([...g.ranking].sort(), [0, 1, 2, 3]);
    assert.ok(g.f <= MAX_SECONDS * FPS);
    secs.push(g.f / FPS);
  }
  secs.sort((a, b) => a - b);
  console.log("Quad Pong Dauer median", Math.round(secs[20]), "min", Math.round(secs[0]), "max", Math.round(secs[39]));
});

test("Fehlschlag kostet ein Leben, drei sind raus", () => {
  const g = new PongGame(1, [null, null, null, null]);
  g.pending = [];
  const p = g.pl[0];
  p.target = 20; p.pad = 20;
  for (let k = 0; k < 3; k++) {
    g.balls = [{ id: 99 + k, x: 150, y: 160, vx: 0, vy: 200, owner: -1, smash: false }];
    for (let s = 0; s < 10; s++) g.step();
  }
  assert.equal(p.lives, 0);
  assert.equal(p.alive, false);
});

test("Schlaeger trifft: Ball prallt zurueck, SMASH macht ihn schneller", () => {
  const g = new PongGame(1, [null, null, null, null]);
  g.pending = [];
  const p = g.pl[0];
  p.pad = p.target = 86; p.cd = 0;
  g.input(0, { b: 1 });
  g.balls = [{ id: 1, x: 86, y: 150, vx: 0, vy: 150, owner: -1, smash: false }];
  for (let s = 0; s < 8; s++) g.step();
  const b = g.balls[0];
  assert.ok(b.vy < 0, "zurueck");
  assert.ok(Math.hypot(b.vx, b.vy) > 190, "SMASH schneller");
});

test("Ansicht: eigene Seite liegt fuer jeden Sitz unten, rechts bleibt rechts", () => {
  const mids = [[SIZE / 2, SIZE], [SIZE / 2, 0], [0, SIZE / 2], [SIZE, SIZE / 2]];
  for (let s = 0; s < 4; s++) {
    const T = view(s);
    const [, y] = T(...mids[s]);
    assert.equal(y, AY0 + SIZE, `Sitz ${s} unten`);
    // Schlaeger entlang der eigenen Seite in Richtung SCREEN_SIGN bewegen -> Bildschirm-x waechst
    const along = (a) => (s < 2 ? [a, mids[s][1]] : [mids[s][0], a]);
    const [x1] = T(...along(80)), [x2] = T(...along(80 + SCREEN_SIGN[s] * 10));
    assert.ok(x2 > x1, `Sitz ${s} rechts`);
  }
  assert.ok(AX0 >= 0);
});

test("Schwierigkeit: ein durchschnittlicher Mensch hat faire Chancen", () => {
  const r = human(150);
  console.log("Pong Mensch vs Bots:", JSON.stringify(r));
  assert.ok(r.win >= 0.1 && r.win <= 0.6, String(r.win));
});
