import { test } from "node:test";
import assert from "node:assert/strict";
import { SumoGame, FPS, MAX_SECONDS } from "../public/js/sumo.js";

test("vier Bots spielen eine Runde zu Ende", () => {
  const secs = [], wins = [0, 0, 0, 0];
  for (let seed = 1; seed <= 200; seed++) {
    const g = new SumoGame(seed, [0, 1, 2, 3].map(() => ({ skill: 0.6 })));
    while (!g.over) g.step();
    assert.equal(new Set(g.ranking).size, 4);
    secs.push(g.f / FPS);
    wins[g.ranking[0]]++;
  }
  secs.sort((a, b) => a - b);
  console.log("Dauer median", secs[100].toFixed(1), "min", secs[0].toFixed(1), "max", secs[199].toFixed(1), "Siege", wins);
  assert.ok(secs[199] <= MAX_SECONDS + 0.1);
  assert.ok(Math.min(...wins) > 20, "kein Startplatz darf stark bevorzugt sein");
});

test("ein stillstehender Mensch verliert nicht sofort, ein Dash wirkt", () => {
  const g = new SumoGame(7, [null, { skill: 0.5 }, { skill: 0.5 }, { skill: 0.5 }]);
  const x0 = g.pucks[0].y;
  g.pucks[0].cd = 0;
  g.setInput(0, 0, -1, true);
  g.step();
  assert.ok(g.pucks[0].vy < -100);
  assert.ok(g.pucks[0].y < x0);
  assert.ok(g.events.some((e) => e[0] === "dash" && e[1] === 0));
});

test("Eingaben werden begrenzt", () => {
  const g = new SumoGame(1, [null, null, null, null]);
  g.setInput(0, 50, 50, false);
  assert.ok(Math.hypot(g.inputs[0].x, g.inputs[0].y) <= 1.0001);
  g.setInput(1, NaN, Infinity, false);
  assert.equal(g.inputs[1].x, 0);
});

test("Schwierigkeit: ein durchschnittlicher Mensch hat faire Chancen gegen die Bots", async () => {
  const { stats } = await import("./human.mjs");
  const s = stats(200, (r) => 0.35 + r() * 0.5);
  console.log("Mensch gegen Bots", s);
  assert.ok(s.places[0] / 200 >= 0.25, "zu selten Sieger");
  assert.ok(s.places[3] / 200 <= 0.3, "zu oft Letzter");
});
