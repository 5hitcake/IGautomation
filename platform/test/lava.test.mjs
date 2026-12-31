import test from "node:test";
import assert from "node:assert/strict";
import { LavaGame, makePlatforms, FPS, MAX_SECONDS, JUMP_V, GRAV } from "../public/js/lavaclimb.js";
import { stats as human } from "./human_lava.mjs";

test("Plattformen: gleicher Seed = gleiche Welt (Server und Browser), jede Reihe erreichbar", () => {
  const a = makePlatforms(1234), b = makePlatforms(1234);
  assert.deepEqual(a.plats, b.plats);
  const apex = JUMP_V * JUMP_V / (2 * GRAV);
  for (let r = 1; r < a.byRow.length; r++) {
    const dy = a.plats[a.byRow[r][0]].y - a.plats[a.byRow[r - 1][0]].y;
    assert.ok(dy < apex - 6, `Reihe ${r} zu hoch`);
  }
});

test("Bot-Runden enden mit vollstaendiger Rangliste", () => {
  const secs = [];
  for (let seed = 1; seed <= 30; seed++) {
    const g = new LavaGame(seed, [0, 1, 2, 3].map(() => ({ skill: 0.4 })));
    while (!g.over) g.step();
    assert.deepEqual([...g.ranking].sort(), [0, 1, 2, 3]);
    assert.ok(g.f <= MAX_SECONDS * FPS);
    secs.push(g.f / FPS);
  }
  secs.sort((a, b) => a - b);
  console.log("Lava Dauer median", Math.round(secs[15]), "min", Math.round(secs[0]), "max", Math.round(secs[29]));
  assert.ok(secs[15] > 18);
});

test("Mensch: Stick bewegt, JUMP springt, Sprung kurz vor der Landung wird gemerkt", () => {
  const g = new LavaGame(7, [null, { skill: 0.3 }, { skill: 0.3 }, { skill: 0.3 }]);
  const p = g.pl[0], x0 = p.x;
  g.input(0, { x: 1 });
  for (let k = 0; k < 10; k++) g.step();
  assert.ok(p.x > x0 + 20, "nach rechts gelaufen");
  g.input(0, { x: 0, j: 1 });
  g.step();
  assert.equal(p.on, null);
  assert.ok(p.vy > 0);
  let k = 0;
  while (p.on === null && k++ < 200) { if (p.vy < -150 && p.jumpReq < 0) g.input(0, { j: 1 }); g.step(); }
  // nach der Landung sofort wieder abgesprungen (gemerkter Sprung)
  g.step();
  assert.ok(p.on === null && p.vy > 0, "gemerkter Sprung ausgeloest");
});

test("Schwierigkeit: ein schwaecherer Spieler hat Chancen", () => {
  const r = human(100);
  console.log("Lava Mensch vs Bots:", JSON.stringify(r));
  assert.ok(r.win >= 0.04 && r.win <= 0.6, String(r.win));
});
