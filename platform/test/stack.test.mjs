import { test } from "node:test";
import assert from "node:assert/strict";
import { BlockGame, FPS, MAX_SECONDS, COLS, ROWS, fits, act, spawnPiece, encodeBoard, decodeBoard } from "../public/js/blockstack.js";

test("vier Bots spielen Block Stack zu Ende, faire Laengen", () => {
  const secs = [];
  for (let seed = 1; seed <= 60; seed++) {
    const g = new BlockGame(seed, [0, 1, 2, 3].map(() => ({ skill: 0.4 })));
    while (!g.over) g.step();
    assert.equal(new Set(g.ranking).size, 4);
    secs.push(g.f / FPS);
  }
  secs.sort((a, b) => a - b);
  console.log("Block Stack Dauer median", secs[30].toFixed(0), "min", secs[0].toFixed(0), "max", secs[59].toFixed(0));
  assert.ok(secs[59] <= MAX_SECONDS + 0.1);
  assert.ok(secs[30] > 40 && secs[30] <= MAX_SECONDS, "Runden sollen etwa 1-2 Minuten dauern");
});

test("Aktionen: schieben, drehen, fallen lassen, Wand", () => {
  const b = new Uint8Array(COLS * ROWS);
  const pc = spawnPiece(2);   // T
  assert.ok(act(b, pc, "l"));
  for (let k = 0; k < 12; k++) act(b, pc, "l");
  assert.equal(pc.x, 0);
  assert.ok(!act(b, pc, "l"));
  assert.ok(act(b, pc, "cw"));
  act(b, pc, "h");
  assert.ok(!fits(b, pc.type, pc.rot, pc.x, pc.y + 1));
  assert.deepEqual(decodeBoard(encodeBoard(b)), b);
});

test("Mensch: Hard Drop sperrt sofort, Eingaben werden bestaetigt, unsinnige Eingaben ignoriert", () => {
  const g = new BlockGame(3, [null, { skill: 0.5 }, { skill: 0.5 }, { skill: 0.5 }]);
  g.step();
  const n0 = g.pl[0].n;
  g.input(0, { a: ["l", "l", "h", "evil", 42], q: 3, s: 0 });
  g.step();
  assert.equal(g.pl[0].n, n0 + 1, "neuer Stein nach Hard Drop");
  assert.equal(g.pl[0].ack, 3);
  assert.ok(g.events.some((e) => e[0] === "drop" && e[1] === 0));
  g.input(0, { a: "nope", q: NaN });
  g.step();
});

test("2+ Reihen schicken Muell an einen Gegner", () => {
  const g = new BlockGame(5, [null, null, null, null]);
  const p = g.pl[0];
  for (let y = ROWS - 2; y < ROWS; y++) for (let x = 0; x < COLS; x++) if (x !== 0) p.board[y * COLS + x] = 8;
  p.pc = { type: 0, rot: 1, x: -2, y: ROWS - 5, fy: 0, lock: 0, resets: 0 };   // I senkrecht in Spalte 0
  assert.ok(fits(p.board, 0, 1, -2, ROWS - 5));
  g.input(0, { a: ["h"], q: 1 });
  g.step();
  const atk = g.events.find((e) => e[0] === "atk");
  assert.ok(atk && atk[1] === 0 && atk[3] === 1);
  assert.equal(g.pl[atk[2]].pending, 1);
});

test("Schwierigkeit: ein durchschnittlicher Mensch hat faire Chancen", async () => {
  const { stats } = await import("./human_stack.mjs");
  const s = stats(120);
  console.log("Mensch vs Bots:", s);
  assert.ok(s.win >= 0.18, `zu schwer: ${s.win}`);
  assert.ok(s.last <= 0.4, `zu oft Letzter: ${s.last}`);
});

test("Troedeln lohnt sich nicht: wer Steine nur langsam fallen laesst, gewinnt (fast) nie", () => {
  let wins = 0;
  for (let seed = 1; seed <= 80; seed++) {
    const g = new BlockGame(seed, [null, { skill: 0.3 }, { skill: 0.4 }, { skill: 0.5 }]);
    while (!g.over) g.step();   // Mensch tut nichts: Steine fallen nur durch die Schwerkraft
    if (g.ranking[0] === 0) wins++;
  }
  console.log("Troedler-Siege", wins, "von 80");
  assert.ok(wins <= 4, `Troedeln gewinnt zu oft: ${wins}`);
});

test("Rangfolge nach Reihen, Ausgeschiedene behalten ihre Reihen", () => {
  const g = new BlockGame(9, [null, null, null, null]);
  for (const [i, n] of [[0, 5], [1, 9], [2, 9], [3, 0]]) { g.pl[i].score = n; g.pl[i].lines = n; }
  g.out(g.pl[1]);
  g.finish();
  assert.deepEqual(g.ranking, [2, 1, 0, 3]);
});

test("nie unsichtbare Bloecke: ueber dem sichtbaren Feld liegt bei Lebenden nichts", async () => {
  const { HIDDEN } = await import("../public/js/blockstack.js");
  for (let seed = 1; seed <= 40; seed++) {
    const g = new BlockGame(seed, [0, 1, 2, 3].map(() => ({ skill: 0.3 })));
    while (!g.over) {
      g.step();
      for (const p of g.pl) {
        if (!p.alive) continue;
        for (let k = 0; k < HIDDEN * COLS; k++) assert.equal(p.board[k], 0, `Seed ${seed}: Block im unsichtbaren Bereich`);
      }
    }
  }
});

test("Muell schiebt einen hohen Stapel ueber den Rand -> raus mit Grund", async () => {
  const { HIDDEN } = await import("../public/js/blockstack.js");
  const g = new BlockGame(4, [null, null, null, null]);
  const p = g.pl[0];
  p.board[HIDDEN * COLS + 9] = 8;   // Block in der obersten sichtbaren Reihe
  assert.equal(g.addGarbage(p, 1), false);
  assert.ok(!p.alive && g.events.some((e) => e[0] === "out" && e[2] === "trash"));
});

test("Letzter Uebriger spielt immer bis die Zeit um ist, auch in Fuehrung", () => {
  const g = new BlockGame(11, [null, null, null, null]);
  g.pl[1].lines = 15;
  for (const i of [1, 2, 3]) g.out(g.pl[i]);
  g.pl[0].lines = 10;
  g.step();
  assert.equal(g.over, false, "darf noch aufholen");
  g.pl[0].lines = 16;
  g.step();
  assert.equal(g.over, false, "auch in Fuehrung bis zum Schluss");
  g.f = MAX_SECONDS * FPS;
  g.step();
  assert.equal(g.over, true);
  assert.equal(g.ranking[0], 0);
});
