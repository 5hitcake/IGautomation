import test from "node:test";
import assert from "node:assert/strict";
import { BombGame, FPS, MAX_SECONDS, FUSE, STARTS, CRATE, EMPTY } from "../public/js/bombgrid.js";
import { stats as human } from "./human_bomb.mjs";

const bots = (s = 0.5) => [0, 1, 2, 3].map(() => ({ skill: s }));

test("Bot-Runden enden mit einem Sieger, Bomben fallen, Kisten gehen kaputt", () => {
  const secs = [];
  let booms = 0;
  for (let seed = 1; seed <= 30; seed++) {
    const g = new BombGame(seed, bots(0.45));
    const crates0 = g.grid.flat().filter((v) => v === CRATE).length;
    while (!g.over) { g.step(); booms += g.events.filter((e) => e[0] === "boom").length; }
    assert.deepEqual([...g.ranking].sort(), [0, 1, 2, 3]);
    assert.ok(g.f <= MAX_SECONDS * FPS);
    assert.ok(g.grid.flat().filter((v) => v === CRATE).length < crates0);
    secs.push(g.f / FPS);
  }
  secs.sort((a, b) => a - b);
  console.log("Bomb Grid Dauer median", Math.round(secs[15]), "min", Math.round(secs[0]), "max", Math.round(secs[29]), "Explosionen", booms);
  assert.ok(booms > 100);
});

test("Spieler laeuft, solange die Richtung gehalten wird, und bleibt nach dem Loslassen stehen", () => {
  const g = new BombGame(2, [null, null, null, null]);
  const p = g.pl[0];   // Start unten links, nach oben ist frei
  g.input(0, { d: 0 });
  for (let k = 0; k < 12; k++) g.step();
  assert.ok(p.y < STARTS[0][1], "nach oben gelaufen");
  g.input(0, { d: -1 });
  for (let k = 0; k < 12; k++) g.step();
  const y = p.y;
  for (let k = 0; k < 12; k++) g.step();
  assert.equal(p.y, y);
  assert.equal(p.prog, 0);
});

test("Bombe: explodiert nach der Zuendzeit, Flamme trifft den Leger, der stehen bleibt", () => {
  const g = new BombGame(3, [null, null, null, null]);
  const p = g.pl[0];
  g.input(0, { b: 1 });
  g.step();
  assert.equal(g.bombs.length, 1);
  assert.equal(p.bombs, 0);
  for (let k = 0; k < FUSE + 2; k++) g.step();
  assert.equal(p.alive, false);
  assert.equal(g.grid[STARTS[0][1]][STARTS[0][0]], EMPTY);
});

test("Schwierigkeit: ein schwaecherer Spieler hat faire Chancen", () => {
  const r = human(100);
  console.log("Bomb Mensch vs Bots:", JSON.stringify(r));
  assert.ok(r.win >= 0.1 && r.win <= 0.6, String(r.win));
});

test("Frueh gedrueckte Kurve: laeuft geradeaus weiter und biegt an der naechsten Oeffnung ab; Bomben-Druck wird kurz gemerkt", () => {
  const g = new BombGame(4, [null, null, null, null]);
  const p = g.pl[0];   // Start (1,17): nach oben laufen, rechts ist bei (1,16) eine Saeule (2,16)
  g.grid[15][1] = 0; g.grid[16][1] = 0; g.grid[15][2] = 0;
  g.input(0, { d: 0 });
  for (let k = 0; k < 3; k++) g.step();
  g.input(0, { d: 1 });   // rechts halten, waehrend (2,16) eine Saeule ist
  for (let k = 0; k < 40 && p.x === 1; k++) g.step();
  assert.equal(p.y, 15, "erst bei (1,15) abgebogen");
  assert.ok(p.x === 2 || p.nx === 2);
  const g2 = new BombGame(4, [null, null, null, null]);
  g2.input(0, { b: 1 }); g2.step();
  g2.input(0, { b: 1 }); g2.step();   // zweite Bombe: keine frei -> gemerkt, verfaellt
  assert.equal(g2.bombs.length, 1);
  for (let k = 0; k < 15; k++) g2.step();
  assert.equal(g2.pl[0].bombReq, 0);
});
