// Simulierter Durchschnitts-Mensch fuer COIN MAZE: plant wie ein mittelmaessiger Bot, entscheidet aber
// nur alle ~200 ms neu (Reaktionszeit) und sieht Monster manchmal zu spaet.
import { MazeGame, FPS } from "../public/js/coinmaze.js";
import { botSkill } from "../public/js/games.js";
import { rng } from "../public/js/sumo.js";

export function stats(n = 150, react = 6) {
  let wins = 0, last = 0, coins = 0;
  for (let seed = 1; seed <= n; seed++) {
    const R = rng(seed * 7 + 1), H = rng(seed * 13 + 5);
    const g = new MazeGame(seed, [null, ...[1, 2, 3].map(() => ({ skill: botSkill("coinmaze", R.random) }))]);
    let wait = 0;
    while (!g.over) {
      if (--wait <= 0) {
        wait = react + Math.floor(H.random() * 4);
        g.bots[0] = { skill: 0.4 };
        const me = g.pl[0];   // plant vom Feld aus, auf das man gerade zulaeuft (wie ein Mensch, der vorausschaut)
        const d = g.botDir({ i: 0, x: me.nx, y: me.ny, power: me.power });
        g.bots[0] = null;
        if (d >= 0) g.input(0, { d });
        if (H.random() < 0.01) g.input(0, { b: 1 });
      }
      g.step();
    }
    if (g.ranking[0] === 0) wins++;
    if (g.ranking[3] === 0) last++;
    coins += g.pl[0].score;
  }
  return { win: wins / n, last: last / n, coins: coins / n };
}

if (import.meta.url === `file://${process.argv[1]}`) { const t = Date.now(); console.log(stats(), (Date.now() - t) + " ms"); }
