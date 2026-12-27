import test from "node:test";
import assert from "node:assert/strict";
import { SnakeGame, FPS, MAX_SECONDS, COLS, ROWS, decodeGrid } from "../public/js/snakes.js";
import { stats as human } from "./human_snakes.mjs";

const bots = (s = 0.5) => [0, 1, 2, 3].map(() => ({ skill: s }));

test("Bot-Runden enden mit gueltiger Rangfolge", () => {
  const secs = [];
  for (let seed = 1; seed <= 60; seed++) {
    const g = new SnakeGame(seed, bots(0.3));
    while (!g.over) g.step();
    assert.deepEqual([...g.ranking].sort(), [0, 1, 2, 3]);
    assert.ok(g.f <= MAX_SECONDS * FPS);
    secs.push(g.f / FPS);
  }
  secs.sort((a, b) => a - b);
  console.log("Light Snakes Dauer median", Math.round(secs[30]), "min", Math.round(secs[0]), "max", Math.round(secs[59]));
  assert.ok(secs[30] > 12 && secs[30] < 60);
});

test("Spieler lenkt: Richtung wird uebernommen, Umkehren nicht", () => {
  const g = new SnakeGame(3, [null, null, null, null]);
  const s = g.sn[0];                  // faehrt nach oben
  g.input(0, { d: 2 });               // umdrehen geht nicht
  for (let k = 0; k < 10; k++) g.step();
  assert.equal(s.d, 0);
  g.input(0, { d: 1 });
  for (let k = 0; k < 10; k++) g.step();
  assert.equal(s.d, 1);
});

test("Wand trifft -> raus, Spur wird grau, letzter gewinnt", () => {
  const g = new SnakeGame(5, [null, null, null, null]);
  while (!g.over) g.step();           // alle fahren geradeaus in die Wand
  assert.ok(g.sn.every((s) => !s.alive) || g.sn.filter((s) => s.alive).length === 1);
  assert.ok(g.grid.every((v) => v === 0 || v === 9 || g.sn[v - 1]?.alive));
});

test("Boost: schneller, danach Abklingzeit", () => {
  const g = new SnakeGame(7, [null, null, null, null]);
  for (let k = 0; k < 2 * FPS + 1; k++) g.step();
  const s = g.sn[0];
  g.input(0, { d: 1 });
  g.input(0, { b: 1 });
  g.step();
  assert.ok(s.boost > 0 && s.cd > 0);
  const cd = s.cd;
  g.input(0, { b: 1 });
  g.step();
  assert.equal(s.cd, cd - 1, "kein zweiter Boost waehrend der Abklingzeit");
});

test("Browser bekommt denselben Feldstand (Komplett + Aenderungen)", () => {
  const g = new SnakeGame(9, bots());
  let grid = null;
  while (!g.over && g.f < 20 * FPS) {
    g.step();
    const s = JSON.parse(JSON.stringify(g.snapshot()));
    if (s.g) grid = decodeGrid(s.g);
    for (const [i, x, y] of s.c) grid[y * COLS + x] = i + 1;
    for (const e of s.e) if (e[0] === "out") for (let k = 0; k < grid.length; k++) if (grid[k] === e[1] + 1) grid[k] = 9;
    assert.deepEqual([...grid], [...g.grid]);
  }
  assert.equal(grid.length, COLS * ROWS);
});

test("Schwierigkeit: ein durchschnittlicher Mensch hat faire Chancen", () => {
  const r = human(200);
  console.log("Snakes Mensch vs Bots:", JSON.stringify(r));
  assert.ok(r.win >= 0.1, "zu schwer: " + r.win);
  assert.ok(r.win <= 0.6, "zu leicht: " + r.win);
});
