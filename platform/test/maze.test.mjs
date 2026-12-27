import test from "node:test";
import assert from "node:assert/strict";
import { MazeGame, FPS, MAX_SECONDS, MC, MR } from "../public/js/coinmaze.js";
import { stats as human } from "./human_maze.mjs";

const bots = (s = 0.5) => [0, 1, 2, 3].map(() => ({ skill: s }));

test("Bot-Runden: 60 s, gueltige Rangfolge nach Muenzen", () => {
  for (let seed = 1; seed <= 15; seed++) {
    const g = new MazeGame(seed, bots(0.4));
    while (!g.over) g.step();
    assert.equal(g.f, MAX_SECONDS * FPS);
    assert.deepEqual([...g.ranking].sort(), [0, 1, 2, 3]);
    for (let k = 1; k < 4; k++) assert.ok(g.pl[g.ranking[k - 1]].score >= g.pl[g.ranking[k]].score);
    assert.ok(g.pl.some((p) => p.score > 20), "Bots sammeln Muenzen");
  }
});

test("Labyrinth: alle freien Felder erreichbar, Startfelder frei", () => {
  for (let seed = 1; seed <= 30; seed++) {
    const g = new MazeGame(seed, bots());
    const seen = new Set(["1,19"]), q = [[1, MR - 2]];
    while (q.length) {
      const [x, y] = q.pop();
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const nx = x + dx, ny = y + dy;
        if (g.open(nx, ny) && !seen.has(nx + "," + ny)) { seen.add(nx + "," + ny); q.push([nx, ny]); }
      }
    }
    let open = 0;
    for (let y = 0; y < MR; y++) for (let x = 0; x < MC; x++) if (g.open(x, y)) open++;
    assert.equal(seen.size, open, `Seed ${seed}`);
  }
});

test("Spieler: Wunschrichtung wird an der naechsten Abzweigung genommen, Umdrehen sofort", () => {
  const g = new MazeGame(2, [null, null, null, null]);
  for (const m of g.mon) m.release = 1e9;
  const p = g.pl[0];
  const free = [0, 1, 2, 3].filter((d) => g.open(p.x + [0, 1, 0, -1][d], p.y + [-1, 0, 1, 0][d]));
  g.input(0, { d: free[0] });
  g.step();
  assert.equal(p.d, free[0]);
  for (let k = 0; k < 2; k++) g.step();
  const before = [p.x, p.nx];
  g.input(0, { d: (p.d + 2) % 4 });
  assert.deepEqual([p.x, p.nx], [before[1], before[0]]);
});

test("Monster faengt: Viertel der Muenzen weg, zurueck zum Start", () => {
  const g = new MazeGame(3, [null, null, null, null]);
  const p = g.pl[0], m = g.mon[0];
  p.score = 20;
  m.release = 0; m.reset(p.x, p.y);
  g.step();
  assert.equal(p.score, 15);
  assert.ok(p.stun > 0);
});

test("Schwierigkeit: ein durchschnittlicher Mensch hat faire Chancen", () => {
  const r = human(120);
  console.log("Maze Mensch vs Bots:", JSON.stringify(r));
  assert.ok(r.win >= 0.1, "zu schwer: " + r.win);
  assert.ok(r.win <= 0.6, "zu leicht: " + r.win);
});

test("Netz-Ausgleich: Tipp kurz nach der Abzweigung biegt trotzdem dort ab", () => {
  const g = new MazeGame(5, [null, null, null, null]);
  for (const m of g.mon) m.release = 1e9;
  const p = g.pl[0];
  g.input(0, { d: 0 });
  for (let k = 0; k < 40; k++) g.step();   // laeuft hoch bis (1,15)
  g.input(0, { d: 1 });
  while (p.x < 4) g.step();               // nach rechts durch den Gang
  // jetzt eine Abzweigung nach oben/unten suchen, an der man gerade vorbei ist
  let found = false;
  for (let k = 0; k < 120 && !found; k++) {
    g.step();
    const last = p.trail[p.trail.length - 1];
    for (const d of [0, 2]) {
      const [dx, dy] = [0, d === 0 ? -1 : 1];
      if (last && last.f === g.f - 1 && g.open(last.x + dx, last.y + dy) && !g.open(p.nx + dx, p.ny + dy)) {
        g.step(); g.step();               // Tipp kommt 2 Frames zu spaet
        g.input(0, { d });
        assert.equal(p.x, last.x); assert.equal(p.ny, last.y + dy);
        found = true; break;
      }
    }
  }
  assert.ok(found, "Testsituation gefunden");
});
